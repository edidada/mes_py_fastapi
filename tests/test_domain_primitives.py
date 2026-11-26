"""C6 领域层原语测试：验证 domain 与 contract 导出一致（向后兼容）。"""

from app import contract
from app.domain import correlation_id as d_corr
from app.domain import gen_id as d_gen_id
from app.domain import gen_uuid_short as d_uuid
from app.domain import utc_date as d_date
from app.domain import utc_now as d_now


def test_contract_reexports_domain_primitives() -> None:
    """contract 导出的必须是 domain 的同一函数对象，保证行为完全一致。"""
    assert contract.utc_now is d_now
    assert contract.utc_date is d_date
    assert contract.correlation_id is d_corr
    assert contract.gen_id is d_gen_id
    assert contract.gen_uuid_short is d_uuid


def test_domain_time_behavior() -> None:
    assert d_date("2026-11-26T10:00:00Z") == "2026-11-26"
    assert len(d_now()) == 20
    assert d_now().endswith("Z")


def test_domain_ids_behavior() -> None:
    assert d_corr("given") == "given"
    auto = d_corr()
    assert auto.startswith("corr-")
    assert d_gen_id("WO").startswith("WO-")
    assert len(d_uuid()) == 36


def test_envelopes_still_work() -> None:
    """信封函数仍可用且使用领域时间原语。"""
    env = contract.ok({"x": 1}, "cid")
    assert env["data"] == {"x": 1}
    assert env["meta"]["correlationId"] == "cid"
    assert env["meta"]["generatedAt"].endswith("Z")
    listed = contract.list_envelope([1, 2], "cid", page=2, page_size=1)
    assert listed["meta"]["total"] == 2
    assert listed["meta"]["page"] == 2
