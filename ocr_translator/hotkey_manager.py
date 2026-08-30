from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable, Optional

from PyQt6.QtCore import QAbstractNativeEventFilter


@dataclass
class _HotkeyBinding:
    """一个已注册全局快捷键的完整状态。"""

    hotkey_id: int
    shortcut: str
    callback: Callable[[], None]


class GlobalHotkeyManager(QAbstractNativeEventFilter):
    """
    Windows 全局快捷键管理器，可同时管理多个命名快捷键。

    每个快捷键占用独立的 RegisterHotKey ID；WM_HOTKEY 消息按
    wParam 中的 ID 分发到对应回调。
    """

    WM_HOTKEY = 0x0312
    FIRST_HOTKEY_ID = 1001

    def __init__(self) -> None:
        super().__init__()
        # name -> binding；_bindings_by_id 是其按 hotkey_id 的反查索引。
        self._bindings: dict[str, _HotkeyBinding] = {}
        self._bindings_by_id: dict[int, _HotkeyBinding] = {}
        self._next_hotkey_id = self.FIRST_HOTKEY_ID

    def nativeEventFilter(self, event_type, message):
        if event_type != b"windows_generic_MSG":
            return False, 0

        msg = wintypes.MSG.from_address(int(message))
        if msg.message == self.WM_HOTKEY:
            binding = self._bindings_by_id.get(int(msg.wParam))
            if binding is not None:
                binding.callback()
                return True, 0

        return False, 0

    def current_shortcut(self, name: str) -> str:
        """返回指定名称当前已注册的快捷键文本；未注册时返回空串。"""
        binding = self._bindings.get(name)
        return binding.shortcut if binding is not None else ""

    def register_shortcut(
        self,
        name: str,
        shortcut_text: str,
        callback: Callable[[], None],
    ) -> None:
        """
        事务性注册 / 切换名为 name 的全局快捷键。

        先完成格式解析，再注销旧快捷键并尝试注册新快捷键；如果注册失败，
        会立即恢复旧快捷键，避免应用进入“没有可用快捷键”的状态。
        """
        normalized = self._normalize_shortcut_text(shortcut_text)
        if not normalized:
            raise ValueError("快捷键不能为空。")

        # 在动旧注册前先完成全部格式验证。
        modifier, vk = self._parse_qt_shortcut(normalized)

        old_binding = self._bindings.get(name)
        if (
            old_binding is not None
            and old_binding.shortcut == normalized
            and old_binding.callback == callback
        ):
            return

        old_shortcut = old_binding.shortcut if old_binding is not None else ""
        # ID 按名称保持稳定：重新注册复用原 ID，新名称分配新 ID。
        hotkey_id = (
            old_binding.hotkey_id if old_binding is not None else self._next_hotkey_id
        )

        self.unregister_shortcut(name)

        user32 = ctypes.windll.user32
        success = user32.RegisterHotKey(None, hotkey_id, modifier, vk)
        if success:
            if old_binding is None:
                self._next_hotkey_id += 1
            binding = _HotkeyBinding(hotkey_id, normalized, callback)
            self._bindings[name] = binding
            self._bindings_by_id[hotkey_id] = binding
            return

        restore_error = ""
        if old_binding is not None:
            try:
                old_modifier, old_vk = self._parse_qt_shortcut(old_shortcut)
                if user32.RegisterHotKey(None, hotkey_id, old_modifier, old_vk):
                    self._bindings[name] = old_binding
                    self._bindings_by_id[hotkey_id] = old_binding
                else:
                    restore_error = "，且旧快捷键恢复失败"
            except Exception:
                restore_error = "，且旧快捷键恢复失败"

        raise RuntimeError(
            f"全局快捷键注册失败：{normalized}。该快捷键可能已被其他程序占用{restore_error}。"
        )

    def unregister_shortcut(self, name: str) -> None:
        binding = self._bindings.pop(name, None)
        if binding is not None:
            self._bindings_by_id.pop(binding.hotkey_id, None)
            ctypes.windll.user32.UnregisterHotKey(None, binding.hotkey_id)

    def unregister_all(self) -> None:
        for name in list(self._bindings):
            self.unregister_shortcut(name)

    @staticmethod
    def _normalize_shortcut_text(shortcut_text: str) -> str:
        return shortcut_text.split(",", 1)[0].strip()

    @classmethod
    def _parse_qt_shortcut(cls, shortcut_text: str) -> tuple[int, int]:
        parts = [part.strip() for part in shortcut_text.split("+") if part.strip()]
        if not parts:
            raise ValueError("快捷键不能为空。")

        modifier_map = {
            "CTRL": 0x0002,
            "CONTROL": 0x0002,
            "ALT": 0x0001,
            "SHIFT": 0x0004,
            "META": 0x0008,
            "WIN": 0x0008,
        }

        modifier = 0
        key_part = ""

        for part in parts:
            upper = part.upper()
            if upper in modifier_map:
                modifier |= modifier_map[upper]
            else:
                key_part = upper

        if not key_part:
            raise ValueError("快捷键必须包含一个主键。")

        vk = cls._key_to_vk(key_part)
        if vk is None:
            raise ValueError(f"暂不支持的快捷键主键：{key_part}")

        return modifier, vk

    @staticmethod
    def _key_to_vk(key_part: str) -> Optional[int]:
        if len(key_part) == 1:
            ch = key_part.upper()
            if "A" <= ch <= "Z" or "0" <= ch <= "9":
                return ord(ch)

        function_keys = {f"F{i}": 0x6F + i for i in range(1, 25)}
        if key_part in function_keys:
            return function_keys[key_part]

        extra_keys = {
            "SPACE": 0x20,
            "TAB": 0x09,
            "BACKSPACE": 0x08,
            "ESC": 0x1B,
            "ESCAPE": 0x1B,
            "ENTER": 0x0D,
            "RETURN": 0x0D,
            "LEFT": 0x25,
            "UP": 0x26,
            "RIGHT": 0x27,
            "DOWN": 0x28,
            "HOME": 0x24,
            "END": 0x23,
            "PAGEUP": 0x21,
            "PAGEDOWN": 0x22,
            "INSERT": 0x2D,
            "DELETE": 0x2E,
        }
        return extra_keys.get(key_part)
