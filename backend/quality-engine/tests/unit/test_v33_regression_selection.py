from types import SimpleNamespace
import pytest

from api_discovery.test_assets.regression import RegressionSelectionError, RegressionSelectionService


class Projects:
    def get(self, project_id):
        return {"id": project_id}


def _service(tmp_path, monkeypatch, changes=None, impacts=None):
    import api_discovery.test_assets.regression as module

    class QualityRepo:
        def __init__(self, root): pass
        def load_diff(self, diff_id):
            return SimpleNamespace(project_id="p1", base_snapshot_id="a"*64, head_snapshot_id="b"*64,
                changes=tuple(SimpleNamespace(asset_key=k) for k in (changes if changes is not None else ["api:p1:GET:/users"])),
                impacts=tuple(SimpleNamespace(asset_key=k) for k in (impacts if impacts is not None else ["api:p1:GET:/users"])))
        def load_snapshot(self, snapshot_id):
            api = SimpleNamespace(api_id="api-users",
                endpoint=SimpleNamespace(http_methods=("GET",), path="/users"))
            return SimpleNamespace(project_id="p1", apis=(api,), schemas=(),
                revision=SimpleNamespace(revision="rev-"+snapshot_id[0]))

    class AnalysisRepo:
        def __init__(self, root): pass
        def list(self, project_id): return []

    class Assets:
        def __init__(self, root): pass
        def list_scenarios(self, project_id): return ()
        def list_cases(self, project_id): return ()

    monkeypatch.setattr(module, "JsonQualityAssetRepository", QualityRepo)
    monkeypatch.setattr(module, "JsonTestAssetRepository", Assets)
    monkeypatch.setattr(module, "JsonAnalysisRepository", AnalysisRepo)
    return RegressionSelectionService(Projects(), tmp_path, tmp_path, tmp_path)


def test_selection_is_explicit_and_never_claims_execution(tmp_path, monkeypatch):
    result = _service(tmp_path, monkeypatch).build("p1", "d"*64)
    assert result["changed_assets"]["api_refs"] == ["api-users"]
    assert result["selection"]["status"] == "human_review_required"
    assert result["execution"]["status"] == "not_started"
    assert result["candidates"] == []


def test_indirect_impact_is_not_misreported_as_direct_change_or_coverage_gap(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch, changes=[], impacts=["api:p1:GET:/users"])
    result = service.build("p1", "d"*64)
    assert result["changed_assets"]["api_refs"] == []
    assert result["impacted_assets"]["api_refs"] == ["api-users"]
    assert result["coverage_gaps"] == []


def test_rejects_invalid_diff_id(tmp_path, monkeypatch):
    with pytest.raises(RegressionSelectionError, match="Invalid diff"):
        _service(tmp_path, monkeypatch).build("p1", "bad")


def test_rejects_selection_outside_candidate_set(tmp_path, monkeypatch):
    with pytest.raises(RegressionSelectionError, match="candidate set"):
        _service(tmp_path, monkeypatch).build("p1", "d"*64, ["unknown-case"])


@pytest.mark.parametrize("value", [("x",), "x", {"x"}, [1], [None]])
def test_service_rejects_non_string_array_selection(tmp_path, monkeypatch, value):
    with pytest.raises(RegressionSelectionError, match="array of strings"):
        _service(tmp_path, monkeypatch).build("p1", "d"*64, value)
