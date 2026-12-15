"""每套 API 的思考程度配置、迁移及 Chat Completions 请求回归测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from ocr_translator.api_worker import ApiWorker
from ocr_translator.config_manager import (
    ApiConfig,
    AppConfig,
    ConfigManager,
    DEFAULT_REASONING_EFFORT,
    REASONING_EFFORT_VALUES,
    normalize_reasoning_effort,
)


INVALID_REASONING_EFFORTS = (
    None,
    True,
    False,
    0,
    1,
    0.5,
    [],
    {},
    ["high"],
    b"high",
    "",
    "  ",
    "default",
    "auto",
    "invalid",
    "very_high",
)


def _profile_dict(profile_id: str, **overrides: Any) -> dict[str, Any]:
    data = {
        "profile_id": profile_id,
        "profile_name": f"Name {profile_id}",
        "api_key": f"test-key-{profile_id}",
        "base_url": "https://example.test/v1/chat/completions",
        "model_name": f"model-{profile_id}",
    }
    data.update(overrides)
    return data


def _split_config_dict() -> dict[str, Any]:
    return {
        "ocr_api_configs": [_profile_dict("ocr-primary")],
        "selected_ocr_api_config_id": "ocr-primary",
        "translation_api_configs": [_profile_dict("translation-primary")],
        "selected_translation_api_config_id": "translation-primary",
        "target_language": "English",
        "ocr_prompt_template": "OCR prompt",
        "translation_prompt_template": "Translation prompt",
        "subtitle_font_size": 22,
    }


class ReasoningEffortNormalizationTests(unittest.TestCase):
    def test_constants_and_backwards_compatible_api_config_default(self) -> None:
        self.assertEqual(DEFAULT_REASONING_EFFORT, "")
        self.assertEqual(
            REASONING_EFFORT_VALUES,
            ("none", "minimal", "low", "medium", "high", "xhigh"),
        )
        config = ApiConfig("id", "name", "test-key", "https://example.test", "model")
        self.assertEqual(config.reasoning_effort, "")

    def test_all_six_levels_are_valid(self) -> None:
        for value in REASONING_EFFORT_VALUES:
            with self.subTest(value=value):
                self.assertEqual(normalize_reasoning_effort(value), value)

    def test_case_and_surrounding_whitespace_are_normalized(self) -> None:
        for value in REASONING_EFFORT_VALUES:
            with self.subTest(value=value):
                self.assertEqual(normalize_reasoning_effort(f" \t{value.upper()}\n"), value)

    def test_default_and_bad_values_fall_back_to_empty_string(self) -> None:
        for value in INVALID_REASONING_EFFORTS:
            with self.subTest(value=value):
                self.assertEqual(normalize_reasoning_effort(value), "")

    def test_ensure_valid_state_normalizes_every_profile_independently(self) -> None:
        values = list(REASONING_EFFORT_VALUES) + list(INVALID_REASONING_EFFORTS)
        config = AppConfig(
            ocr_api_configs=[
                ApiConfig(
                    **_profile_dict(f"ocr-{index}"),
                    reasoning_effort=f" {value.upper()} " if isinstance(value, str) else value,
                )
                for index, value in enumerate(values)
            ],
            translation_api_configs=[
                ApiConfig(**_profile_dict(f"translation-{index}"), reasoning_effort=value)
                for index, value in enumerate(reversed(values))
            ],
        )
        config.ensure_valid_state()

        expected = list(REASONING_EFFORT_VALUES) + [""] * len(INVALID_REASONING_EFFORTS)
        self.assertEqual([item.reasoning_effort for item in config.ocr_api_configs], expected)
        self.assertEqual(
            [item.reasoning_effort for item in config.translation_api_configs],
            list(reversed(expected)),
        )
        for items in (config.ocr_api_configs, config.translation_api_configs):
            for item in items:
                self.assertEqual(item.api_key, f"test-key-{item.profile_id}")


class ReasoningEffortConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ont-reasoning-")
        self.addCleanup(self._tmp.cleanup)
        self.config_path = Path(self._tmp.name) / "config.json"
        self.manager = ConfigManager(self.config_path)

    def _load(self, data: dict[str, Any]) -> AppConfig:
        self.config_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return self.manager.load()

    def _assert_round_trip(self, config: AppConfig) -> AppConfig:
        self.manager.save(config)
        restored = self.manager.load()
        self.assertEqual(asdict(restored), asdict(config))
        return restored

    def test_persistence_round_trip_preserves_all_levels_and_profile_selection(self) -> None:
        values = (DEFAULT_REASONING_EFFORT,) + REASONING_EFFORT_VALUES
        ocr_profiles = [
            ApiConfig(**_profile_dict(f"ocr-{index}"), reasoning_effort=f" {value.upper()} ")
            for index, value in enumerate(values)
        ]
        translation_profiles = [
            ApiConfig(**_profile_dict(f"translation-{index}"), reasoning_effort=value)
            for index, value in enumerate(reversed(values))
        ]
        config = AppConfig(
            ocr_api_configs=ocr_profiles,
            selected_ocr_api_config_id=ocr_profiles[3].profile_id,
            translation_api_configs=translation_profiles,
            selected_translation_api_config_id=translation_profiles[-2].profile_id,
        )
        restored = self._assert_round_trip(config)
        persisted = json.loads(self.config_path.read_text(encoding="utf-8"))

        self.assertNotIn("reasoning_effort", persisted)
        self.assertEqual(
            [item["reasoning_effort"] for item in persisted["ocr_api_configs"]],
            list(values),
        )
        self.assertEqual(
            [item.reasoning_effort for item in restored.translation_api_configs],
            list(reversed(values)),
        )
        self.assertEqual(restored.selected_ocr_api_config_id, ocr_profiles[3].profile_id)
        self.assertEqual(
            restored.selected_translation_api_config_id,
            translation_profiles[-2].profile_id,
        )

    def test_split_structure_preserves_independent_selected_profiles(self) -> None:
        data = _split_config_dict()
        data["ocr_api_configs"].append(_profile_dict("ocr-selected", reasoning_effort=" HIGH "))
        data["translation_api_configs"].append(
            _profile_dict("translation-selected", reasoning_effort=" NoNe ")
        )
        data["selected_ocr_api_config_id"] = "ocr-selected"
        data["selected_translation_api_config_id"] = "translation-selected"
        config = self._load(data)

        self.assertEqual(config.get_selected_ocr_api_config().reasoning_effort, "high")
        self.assertEqual(config.get_selected_translation_api_config().reasoning_effort, "none")
        self.assertEqual(config.ocr_api_configs[0].reasoning_effort, "")
        self.assertEqual(config.translation_api_configs[0].reasoning_effort, "")
        self._assert_round_trip(config)

    def test_missing_effort_in_all_supported_structures_keeps_api_keys(self) -> None:
        cases = (
            ("split", _split_config_dict(), "test-key-ocr-primary", "test-key-translation-primary"),
            (
                "legacy-list",
                {"api_configs": [_profile_dict("shared")], "selected_api_config_id": "shared"},
                "test-key-shared",
                "test-key-shared",
            ),
            ("legacy-flat", _profile_dict("flat"), "test-key-flat", "test-key-flat"),
        )
        for structure, data, ocr_key, translation_key in cases:
            with self.subTest(structure=structure):
                config = self._load(data)
                self.assertEqual(config.get_selected_ocr_api_config().reasoning_effort, "")
                self.assertEqual(config.get_selected_translation_api_config().reasoning_effort, "")
                self.assertEqual(config.ocr_api_configs[0].api_key, ocr_key)
                self.assertEqual(config.translation_api_configs[0].api_key, translation_key)
                self._assert_round_trip(config)

    def test_legacy_profile_list_migrates_effort_into_independent_clones(self) -> None:
        data = {
            "api_configs": [
                _profile_dict("shared-first", reasoning_effort=" HIGH "),
                _profile_dict("shared-selected", reasoning_effort="none"),
            ],
            "selected_api_config_id": "shared-selected",
            "prompt_template": "Legacy translation prompt",
        }
        config = self._load(data)
        for items in (config.ocr_api_configs, config.translation_api_configs):
            self.assertEqual([item.reasoning_effort for item in items], ["high", "none"])
        self.assertEqual(config.selected_ocr_api_config_id, "shared-selected")
        self.assertEqual(config.selected_translation_api_config_id, "shared-selected")
        self.assertEqual(config.translation_prompt_template, "Legacy translation prompt")
        for ocr, translation in zip(config.ocr_api_configs, config.translation_api_configs):
            self.assertIsNot(ocr, translation)

        config.get_selected_ocr_api_config().reasoning_effort = "low"
        self.assertEqual(config.get_selected_translation_api_config().reasoning_effort, "none")
        self._assert_round_trip(config)

    def test_legacy_flat_migrates_effort_into_independent_clones(self) -> None:
        config = self._load(_profile_dict("flat", reasoning_effort=" XHIGH "))
        ocr = config.get_selected_ocr_api_config()
        translation = config.get_selected_translation_api_config()
        self.assertIsNot(ocr, translation)
        self.assertEqual(ocr.reasoning_effort, "xhigh")
        self.assertEqual(translation.reasoning_effort, "xhigh")
        self.assertEqual(ocr.api_key, "test-key-flat")
        self.assertEqual(translation.api_key, "test-key-flat")

        ocr.reasoning_effort = "minimal"
        self.assertEqual(translation.reasoning_effort, "xhigh")
        self._assert_round_trip(config)

    def test_invalid_effort_is_field_local_in_all_supported_structures(self) -> None:
        for value in INVALID_REASONING_EFFORTS:
            split = _split_config_dict()
            split["ocr_api_configs"][0]["reasoning_effort"] = value
            split["translation_api_configs"][0]["reasoning_effort"] = "high"
            cases = (
                ("split", split, "ocr-primary", "translation-primary", "high"),
                (
                    "legacy-list",
                    {"api_configs": [_profile_dict("shared", reasoning_effort=value)]},
                    "shared",
                    "shared",
                    "",
                ),
                ("legacy-flat", _profile_dict("flat", reasoning_effort=value), "flat", "flat", ""),
            )
            for structure, data, ocr_name, translation_name, translation_effort in cases:
                with self.subTest(structure=structure, value=value):
                    # bytes 不能存入 JSON，但字典转换入口也应逐字段容错。
                    config = (
                        ConfigManager._dict_to_config(data)
                        if isinstance(value, bytes)
                        else self._load(data)
                    )
                    self.assertEqual(config.ocr_api_configs[0].reasoning_effort, "")
                    self.assertEqual(
                        config.translation_api_configs[0].reasoning_effort,
                        translation_effort,
                    )
                    for profile, source_name in (
                        (config.ocr_api_configs[0], ocr_name),
                        (config.translation_api_configs[0], translation_name),
                    ):
                        self.assertEqual(profile.api_key, f"test-key-{source_name}")
                        self.assertEqual(profile.model_name, f"model-{source_name}")
                        self.assertEqual(profile.base_url, "https://example.test/v1/chat/completions")
                    if structure == "split":
                        self.assertEqual(config.target_language, "English")
                        self.assertEqual(config.subtitle_font_size, 22)
                    self._assert_round_trip(config)
        self.assertEqual(list(self.config_path.parent.glob("config.json.corrupt-*.bak")), [])

    def test_config_manager_clone_helper_retains_effort_and_is_independent(self) -> None:
        originals = [
            ApiConfig(**_profile_dict("one"), reasoning_effort="none"),
            ApiConfig(**_profile_dict("two"), reasoning_effort="medium"),
        ]
        clones = ConfigManager._clone_api_configs(originals)
        self.assertEqual([asdict(item) for item in clones], [asdict(item) for item in originals])
        for original, clone in zip(originals, clones):
            self.assertIsNot(original, clone)
        clones[0].reasoning_effort = "high"
        self.assertEqual(originals[0].reasoning_effort, "none")

    def test_atomic_save_failure_keeps_existing_file_and_api_keys(self) -> None:
        config = ConfigManager._dict_to_config(_split_config_dict())
        config.ocr_api_configs[0].reasoning_effort = "high"
        self.manager.save(config)
        original_bytes = self.config_path.read_bytes()
        config.ocr_api_configs[0].reasoning_effort = "xhigh"

        with patch.object(ConfigManager, "_atomic_replace", side_effect=OSError("test failure")):
            with self.assertRaisesRegex(RuntimeError, "保存配置失败"):
                self.manager.save(config)

        self.assertEqual(self.config_path.read_bytes(), original_bytes)
        self.assertFalse(self.config_path.with_name(".config.json.tmp").exists())
        restored = self.manager.load()
        self.assertEqual(restored.ocr_api_configs[0].reasoning_effort, "high")
        self.assertEqual(restored.ocr_api_configs[0].api_key, "test-key-ocr-primary")


class ApiWorkerReasoningEffortTests(unittest.TestCase):
    def _run_worker(self, api_config: ApiConfig, **inputs: Any) -> dict[str, Any]:
        response = Mock(spec=requests.Response)
        response.headers = {"Content-Type": "application/json"}
        response.iter_lines.return_value = iter(
            [b'{"choices": [{"message": {"content": "mock result"}}]}']
        )
        session = Mock(spec=requests.Session)
        session.post.return_value = response
        worker = ApiWorker(api_config, "test prompt", **inputs)
        results: list[str] = []
        errors: list[str] = []
        done: list[bool] = []
        worker.finished.connect(results.append)
        worker.error.connect(errors.append)
        worker.done.connect(lambda: done.append(True))

        with patch("ocr_translator.api_worker.requests.Session", return_value=session) as factory:
            worker.run()

        factory.assert_called_once_with()
        session.post.assert_called_once()
        self.assertEqual(session.post.call_args.args, (api_config.base_url,))
        self.assertEqual(
            session.post.call_args.kwargs["headers"]["Authorization"],
            f"Bearer {api_config.api_key}",
        )
        self.assertEqual(results, ["mock result"])
        self.assertEqual(errors, [])
        self.assertEqual(done, [True])
        response.close.assert_called_once_with()
        session.close.assert_called_once_with()
        return session.post.call_args.kwargs["json"]

    def test_payload_adds_only_normalized_top_level_effort_for_all_six_levels(self) -> None:
        baseline = ApiWorker._build_payload("test model", "test prompt", image_base64="image")
        for value in REASONING_EFFORT_VALUES:
            with self.subTest(value=value):
                payload = ApiWorker._build_payload(
                    "test model",
                    "test prompt",
                    image_base64="image",
                    reasoning_effort=f" {value.upper()} ",
                )
                self.assertEqual(payload.pop("reasoning_effort"), value)
                self.assertEqual(payload, baseline)

    def test_payload_omits_default_and_invalid_effort(self) -> None:
        baseline = ApiWorker._build_payload("test model", "test prompt", text_input="source text")
        self.assertNotIn("reasoning_effort", baseline)
        for value in INVALID_REASONING_EFFORTS:
            with self.subTest(value=value):
                payload = ApiWorker._build_payload(
                    "test model", "test prompt", text_input="source text", reasoning_effort=value
                )
                self.assertEqual(payload, baseline)

    def test_mock_requests_send_each_valid_effort_including_explicit_none(self) -> None:
        for value in REASONING_EFFORT_VALUES:
            with self.subTest(value=value):
                api_config = ApiConfig(**_profile_dict("active"), reasoning_effort=f" {value.upper()} ")
                payload = self._run_worker(api_config, image_base64="image")
                self.assertEqual(payload["reasoning_effort"], value)
                self.assertEqual(payload["model"], "model-active")
                self.assertTrue(payload["stream"])
                self.assertEqual(payload["stream_options"], {"include_usage": True})

    def test_mock_requests_omit_default_and_invalid_effort_without_state_validation(self) -> None:
        default_payload = self._run_worker(ApiConfig(**_profile_dict("default")), text_input="source")
        self.assertNotIn("reasoning_effort", default_payload)
        for value in INVALID_REASONING_EFFORTS:
            with self.subTest(value=value):
                api_config = ApiConfig(**_profile_dict("invalid"), reasoning_effort=value)
                payload = self._run_worker(api_config, text_input="source")
                self.assertNotIn("reasoning_effort", payload)

    def test_ocr_and_translation_requests_use_their_own_selected_profiles(self) -> None:
        config = AppConfig(
            ocr_api_configs=[
                ApiConfig(**_profile_dict("ocr-unused"), reasoning_effort="none"),
                ApiConfig(**_profile_dict("ocr-selected"), reasoning_effort=" HIGH "),
            ],
            selected_ocr_api_config_id="ocr-selected",
            translation_api_configs=[
                ApiConfig(**_profile_dict("translation-unused"), reasoning_effort="low"),
                ApiConfig(**_profile_dict("translation-selected"), reasoning_effort=" XHIGH "),
            ],
            selected_translation_api_config_id="translation-selected",
        )
        ocr_payload = self._run_worker(config.get_selected_ocr_api_config(), image_base64="ocr-image")
        self.assertEqual(ocr_payload["reasoning_effort"], "high")
        self.assertEqual(ocr_payload["model"], "model-ocr-selected")
        self.assertEqual(
            ocr_payload["messages"][0]["content"][1]["image_url"]["url"],
            "data:image/png;base64,ocr-image",
        )
        for inputs in ({"text_input": "OCR text"}, {"image_base64": "translation-image"}):
            with self.subTest(inputs=inputs):
                translation_payload = self._run_worker(
                    config.get_selected_translation_api_config(), **inputs
                )
                self.assertEqual(translation_payload["reasoning_effort"], "xhigh")
                self.assertEqual(translation_payload["model"], "model-translation-selected")

    def test_default_in_one_role_does_not_inherit_other_roles_effort(self) -> None:
        for default_role in ("ocr", "translation"):
            with self.subTest(default_role=default_role):
                data = _split_config_dict()
                explicit_role = "translation" if default_role == "ocr" else "ocr"
                data[f"{explicit_role}_api_configs"][0]["reasoning_effort"] = "none"
                config = ConfigManager._dict_to_config(data)
                payloads = {
                    "ocr": self._run_worker(config.get_selected_ocr_api_config(), image_base64="image"),
                    "translation": self._run_worker(
                        config.get_selected_translation_api_config(), image_base64="image"
                    ),
                }
                self.assertNotIn("reasoning_effort", payloads[default_role])
                self.assertEqual(payloads[explicit_role]["reasoning_effort"], "none")

    def test_http_error_is_reported_without_retry_or_downgrade(self) -> None:
        response = Mock(spec=requests.Response)
        response.json.return_value = {"error": {"message": "reasoning_effort is not supported"}}
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=response)
        session = Mock(spec=requests.Session)
        session.post.return_value = response
        worker = ApiWorker(ApiConfig(**_profile_dict("active"), reasoning_effort="high"), "prompt")
        errors: list[str] = []
        results: list[str] = []
        done: list[bool] = []
        worker.error.connect(errors.append)
        worker.finished.connect(results.append)
        worker.done.connect(lambda: done.append(True))

        with patch("ocr_translator.api_worker.requests.Session", return_value=session) as factory:
            worker.run()

        factory.assert_called_once_with()
        session.post.assert_called_once()
        self.assertEqual(session.post.call_args.kwargs["json"]["reasoning_effort"], "high")
        self.assertEqual(errors, ["接口请求失败：reasoning_effort is not supported"])
        self.assertEqual(results, [])
        self.assertEqual(done, [True])
        response.iter_lines.assert_not_called()
        response.close.assert_called_once_with()
        session.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
