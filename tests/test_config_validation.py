"""Config loading should reject bad values loudly instead of failing later."""

import pytest
import yaml

from src.config import ConfigError, _as_bool, _parse_year_value, _validate_companies


class TestYearParsing:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [(3, 3), ("3", 3), ("3+", 3), ("1-5", 5), ("2 - 4", 4), (None, 7)],
    )
    def test_accepts_common_shapes(self, value, expected):
        assert _parse_year_value(value, 7) == expected

    def test_rejects_garbage(self):
        with pytest.raises(ConfigError):
            _parse_year_value("many years", 0)


class TestBooleanCoercion:
    @pytest.mark.parametrize("value", [True, "true", "True", "yes", "1", "on"])
    def test_truthy(self, value):
        assert _as_bool(value, False) is True

    @pytest.mark.parametrize("value", [False, "false", "no", "0", "off"])
    def test_falsey(self, value):
        """YAML-quoted "false" must not be treated as a truthy string."""
        assert _as_bool(value, True) is False

    def test_none_uses_default(self):
        assert _as_bool(None, True) is True


class TestCompanyValidation:
    def test_accepts_valid_company(self):
        companies = [{"name": "Stripe", "sources": [{"type": "greenhouse", "slug": "stripe"}]}]
        assert _validate_companies(companies) == companies

    def test_rejects_missing_name(self):
        with pytest.raises(ConfigError, match="name"):
            _validate_companies([{"sources": [{"type": "greenhouse"}]}])

    def test_rejects_missing_sources(self):
        with pytest.raises(ConfigError, match="sources"):
            _validate_companies([{"name": "Stripe", "sources": []}])

    def test_rejects_unknown_source_type(self):
        with pytest.raises(ConfigError, match="unknown source type"):
            _validate_companies([{"name": "Stripe", "sources": [{"type": "carrier_pigeon"}]}])

    def test_rejects_non_list(self):
        with pytest.raises(ConfigError):
            _validate_companies({"name": "Stripe"})


class TestLoadSettings:
    def _write(self, tmp_path, monkeypatch, config: dict):
        import src.config as config_module

        (tmp_path / "config.yaml").write_text(yaml.safe_dump(config))
        (tmp_path / "companies.yaml").write_text(
            yaml.safe_dump(
                {
                    "companies": [
                        {"name": "Acme", "sources": [{"type": "greenhouse", "slug": "acme"}]}
                    ]
                }
            )
        )
        monkeypatch.setattr(config_module, "ROOT", tmp_path)
        return config_module.load_settings

    def test_rejects_inverted_posting_window(self, tmp_path, monkeypatch):
        load = self._write(
            tmp_path,
            monkeypatch,
            {
                "keywords": ["engineer"],
                "filters": {"posted_min_hours": 100, "posted_max_hours": 10},
            },
        )
        with pytest.raises(ConfigError, match="cannot exceed"):
            load()

    def test_rejects_inverted_experience_band(self, tmp_path, monkeypatch):
        load = self._write(
            tmp_path,
            monkeypatch,
            {
                "keywords": ["engineer"],
                "filters": {"experience_min_years": 9, "experience_max_years": 2},
            },
        )
        with pytest.raises(ConfigError, match="cannot exceed"):
            load()

    def test_rejects_negative_timeout(self, tmp_path, monkeypatch):
        load = self._write(tmp_path, monkeypatch, {"keywords": ["engineer"], "request_timeout": -5})
        with pytest.raises(ConfigError, match="request_timeout"):
            load()

    def test_lowercases_keywords(self, tmp_path, monkeypatch):
        load = self._write(
            tmp_path, monkeypatch, {"keywords": ["Software Engineer", "JAVA Developer"]}
        )
        assert load()["keywords"] == ["software engineer", "java developer"]
