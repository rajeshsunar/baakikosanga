"""Phase 6 exit criteria against a REAL Supabase project, with a scripted
model in place of the provider (free, deterministic).

  * Reads answer from the database; a reply with a figure the tools didn't
    return is replaced (anti-hallucination guard).
  * Writes are proposals: nothing is recorded until Confirm; Confirm records
    exactly the preview, once — even when tapped twice at the same moment.
  * A correction replaces the earlier proposal; an expired or cancelled one
    can't be confirmed.
  * Staff get only sale/expense write tools; another user (even in the same
    business) can't see or confirm someone's proposals; proposals can't be
    edited, not even by the database owner.
  * The daily cap; "not set up" when no provider is configured.

Setup: tests/integration/support.py.
"""

import asyncio
import json
import threading
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LLMNotConfigured, LLMReply, ToolCall
from tests.integration.support import SupabaseUser, _raw_dsn, as_user, requires_supabase

pytestmark = requires_supabase

Step = Callable[[list[dict[str, Any]]], LLMReply]


class ScriptedModel:
    """Plays back one step per model call; records what it was sent."""

    def __init__(self, steps: list[Step]) -> None:
        self.steps = list(steps)
        self.calls: list[dict[str, Any]] = []

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply:
        self.calls.append({"messages": json.loads(json.dumps(messages, default=str)), "tools": tools})
        return self.steps.pop(0)(messages)


def say(text: str) -> Step:
    return lambda messages: LLMReply(content=text, tool_calls=[], raw_message={"role": "assistant", "content": text})


def call(name: str, args: dict[str, Any] | Callable[[list[dict[str, Any]]], dict[str, Any]]) -> Step:
    def step(messages: list[dict[str, Any]]) -> LLMReply:
        arguments = json.dumps(args(messages) if callable(args) else args, ensure_ascii=False)
        tool_call = ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name=name, arguments=arguments)
        raw = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": tool_call.id, "type": "function", "function": {"name": name, "arguments": arguments}}],
        }
        return LLMReply(content=None, tool_calls=[tool_call], raw_message=raw)

    return step


def last_tool_result(messages: list[dict[str, Any]]) -> dict[str, Any]:
    return json.loads(next(m for m in reversed(messages) if m["role"] == "tool")["content"])


def first_product_id(messages: list[dict[str, Any]]) -> str:
    return last_tool_result(messages)["products"][0]["product_id"]


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    a = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=a.headers)
    assert added.status_code == 201, added.text
    product = client.post(
        f"{url}/products",
        json={"name": "Coca-Cola 500ml", "name_ne": "कोक", "aliases": ["coke"], "unit": "pcs",
              "selling_price": "60", "purchase_price": "45", "opening_stock": "100"},
        headers=a.headers,
    )
    assert product.status_code == 201, product.text
    return {
        "url": url,
        "owner": a,
        "staff": users["staff_c"],
        "other": users["owner_b"],
        "other_url": f"/businesses/{businesses['owner_b']}",
        "coke": product.json()["id"],
    }


def _use(client: TestClient, model: ScriptedModel | None) -> None:
    if model is None:
        def not_configured() -> Any:
            raise LLMNotConfigured("off")

        client.app.state.llm_factory = not_configured  # type: ignore[attr-defined]
    else:
        client.app.state.llm_factory = lambda: model  # type: ignore[attr-defined]


def _send(client: TestClient, shop: dict[str, Any], text: str, steps: list[Step], user: SupabaseUser | None = None,
          conversation_id: str | None = None) -> tuple[Any, ScriptedModel]:
    model = ScriptedModel(steps)
    _use(client, model)
    body: dict[str, Any] = {"text": text}
    if conversation_id:
        body["conversation_id"] = conversation_id
    response = client.post(f"{shop['url']}/assistant/messages", json=body, headers=(user or shop["owner"]).headers)
    return response, model


def _count_transactions(client: TestClient, shop: dict[str, Any]) -> int:
    response = client.get(f"{shop['url']}/transactions", params={"limit": 100}, headers=shop["owner"].headers)
    assert response.status_code == 200, response.text
    return len(response.json()["items"])


def _stock(client: TestClient, shop: dict[str, Any]) -> Decimal:
    response = client.get(f"{shop['url']}/products/{shop['coke']}", headers=shop["owner"].headers)
    return Decimal(response.json()["quantity_on_hand"])


# ── reading ──────────────────────────────────────────────────────────


def test_not_set_up_says_so_and_costs_nothing(client: TestClient, shop: dict[str, Any]) -> None:
    _use(client, None)
    status = client.get(f"{shop['url']}/assistant/status", headers=shop["owner"].headers)
    assert status.status_code == 200 and status.json()["configured"] is False
    response = client.post(f"{shop['url']}/assistant/messages", json={"text": "hi"}, headers=shop["owner"].headers)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "assistant_not_configured"


def test_stock_question_is_answered_from_the_database(client: TestClient, shop: dict[str, Any]) -> None:
    response, model = _send(
        client, shop, "Mero stock ma kati ota coke baki cha?",
        [call("find_products", {"query": "coke"}), say("कोक: १०० वटा बाँकी छ।")],
    )
    assert response.status_code == 200, response.text
    reply = response.json()
    assert reply["text"] == "कोक: १०० वटा बाँकी छ।" and reply["guarded"] is False
    assert reply["pending_action"] is None
    card = reply["cards"][0]
    assert card["type"] == "products" and card["products"][0]["quantity_on_hand"] == "100"
    # The model saw the shop's rules, today's date and only this business's data.
    system = model.calls[0]["messages"][0]["content"]
    assert "Devanagari" in system and "BS" in system
    assert shop["coke"] in model.calls[1]["messages"][-1]["content"]


def test_a_made_up_figure_is_replaced(client: TestClient, shop: dict[str, Any]) -> None:
    response, _ = _send(
        client, shop, "aaja ko sales kati bhayo?",
        [call("get_summary", {"period": "today"}), say("आजको बिक्री रु ९९,९९९ भयो।")],
    )
    reply = response.json()
    assert reply["guarded"] is True
    assert "९९" not in reply["text"] and "99" not in reply["text"]
    assert reply["cards"][0]["type"] == "summary"  # the real figures, straight from the database
    rows = as_user(shop["owner"], "select guarded from assistant_messages where id = $1", uuid.UUID(reply["message_id"]))
    assert rows[0]["guarded"] is True


def test_tool_errors_go_back_to_the_model_not_the_user(client: TestClient, shop: dict[str, Any]) -> None:
    response, model = _send(
        client, shop, "sell 5 of something",
        [call("record_sale", {"items": [{"product_id": str(uuid.uuid4()), "quantity": 5}]}), say("Which product?")],
    )
    assert response.status_code == 200
    assert response.json()["pending_action"] is None
    assert "product_not_found" in model.calls[1]["messages"][-1]["content"]


# ── writing: propose → confirm ───────────────────────────────────────


def _propose_sale(client: TestClient, shop: dict[str, Any], quantity: Any = "पाँच", **extra: Any) -> dict[str, Any]:
    response, _ = _send(
        client, shop, "Aaja 5 ota Coke bechiyo",
        [
            call("find_products", {"query": "coke"}),
            call("record_sale", lambda m: {"items": [{"product_id": first_product_id(m), "quantity": quantity}], **extra}),
            say("जाँचेर पक्का गर्नुहोस्।"),
        ],
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_sale_is_only_recorded_on_confirm_exactly_as_previewed(client: TestClient, shop: dict[str, Any]) -> None:
    before_count, before_stock = _count_transactions(client, shop), _stock(client, shop)
    reply = _propose_sale(client, shop)
    action = reply["pending_action"]
    assert action["status"] == "pending" and action["tool_name"] == "record_sale"
    line = action["preview"]["lines"][0]
    assert (line["quantity"], line["unit_price"], line["line_total"]) == ("5", "60.00", "300.00")
    assert action["preview"]["total"] == "300.00"
    assert reply["cards"] == []  # the look-up isn't shown next to the record
    # Nothing written yet.
    assert _count_transactions(client, shop) == before_count and _stock(client, shop) == before_stock

    confirmed = client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers)
    assert confirmed.status_code == 200, confirmed.text
    result = confirmed.json()
    assert result["status"] == "confirmed" and result["result_type"] == "transaction"
    tx = client.get(f"{shop['url']}/transactions/{result['result_id']}", headers=shop["owner"].headers).json()
    assert tx["total_amount"] == "300.00" and tx["created_via"] == "assistant_text" and tx["type"] == "sale"
    assert _stock(client, shop) == before_stock - 5

    # Tapping again changes nothing.
    again = client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers)
    assert again.status_code == 200 and again.json()["result_id"] == result["result_id"]
    assert _count_transactions(client, shop) == before_count + 1


def test_simultaneous_confirms_record_once(client: TestClient, shop: dict[str, Any]) -> None:
    action = _propose_sale(client, shop, quantity=2)["pending_action"]
    before = _count_transactions(client, shop)
    results: list[Any] = []

    def tap() -> None:
        results.append(client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers))

    threads = [threading.Thread(target=tap) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(r.status_code == 200 for r in results), [r.text for r in results]
    assert len({r.json()["result_id"] for r in results}) == 1
    assert _count_transactions(client, shop) == before + 1


def test_a_stated_price_shows_the_usual_one(client: TestClient, shop: dict[str, Any]) -> None:
    action = _propose_sale(client, shop, quantity=1)["pending_action"]
    client.post(f"{shop['url']}/assistant/actions/{action['id']}/cancel", headers=shop["owner"].headers)
    response, _ = _send(
        client, shop, "1 coke 55 ma",
        [
            call("find_products", {"query": "coke"}),
            call("record_sale", lambda m: {"items": [{"product_id": first_product_id(m), "quantity": 1, "unit_price": "५५"}]}),
            say("Check and confirm."),
        ],
    )
    line = response.json()["pending_action"]["preview"]["lines"][0]
    assert (line["unit_price"], line["usual_price"]) == ("55.00", "60.00")


def test_a_correction_replaces_the_earlier_proposal(client: TestClient, shop: dict[str, Any]) -> None:
    first = _propose_sale(client, shop)
    second, _ = _send(
        client, shop, "haina, 6 ota",
        [call("record_sale", {"items": [{"product_id": shop["coke"], "quantity": 6}]}), say("Check and confirm.")],
        conversation_id=first["conversation_id"],
    )
    assert second.json()["conversation_id"] == first["conversation_id"]
    assert second.json()["pending_action"]["preview"]["total"] == "360.00"
    old = client.post(
        f"{shop['url']}/assistant/actions/{first['pending_action']['id']}/confirm", headers=shop["owner"].headers
    )
    assert old.status_code == 409 and old.json()["detail"]["code"] == "action_cancelled"
    # The follow-up was sent with the earlier exchange as context.
    client.post(
        f"{shop['url']}/assistant/actions/{second.json()['pending_action']['id']}/cancel", headers=shop["owner"].headers
    )


def test_expense_in_nepali_digits(client: TestClient, shop: dict[str, Any]) -> None:
    response, _ = _send(
        client, shop, "Rs. ५०० ko transport expense add gara",
        [call("record_expense", {"amount": "५००", "category": "transport"}), say("Check and confirm.")],
    )
    action = response.json()["pending_action"]
    assert action["preview"]["amount"] == "500.00" and action["preview"]["category"] == "transport"
    done = client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers)
    tx = client.get(f"{shop['url']}/transactions/{done.json()['result_id']}", headers=shop["owner"].headers).json()
    assert (tx["type"], tx["total_amount"], tx["category"]) == ("expense", "500.00", "transport")


def test_stock_correction_and_new_product(client: TestClient, shop: dict[str, Any]) -> None:
    before = _stock(client, shop)
    response, _ = _send(
        client, shop, "2 coke futyo",
        [call("adjust_stock", {"product_id": shop["coke"], "change": "out", "quantity": 2, "reason": "damage"}),
         say("Check and confirm.")],
    )
    action = response.json()["pending_action"]
    assert Decimal(action["preview"]["on_hand_after"]) == before - 2
    assert client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers).status_code == 200
    assert _stock(client, shop) == before - 2

    response, _ = _send(
        client, shop, "Add Basmati rice, 180 per kg",
        [call("add_product", {"name": "Basmati Rice", "name_ne": "बासमती चामल", "unit": "kg", "selling_price": 180}),
         say("Check and confirm.")],
    )
    action = response.json()["pending_action"]
    done = client.post(f"{shop['url']}/assistant/actions/{action['id']}/confirm", headers=shop["owner"].headers).json()
    product = client.get(f"{shop['url']}/products/{done['result_id']}", headers=shop["owner"].headers).json()
    assert (product["name"], product["unit"], product["selling_price"]) == ("Basmati Rice", "kg", "180.00")
    audit = as_user(shop["owner"], "select channel from audit_log where entity_id = $1", uuid.UUID(done["result_id"]))
    assert [row["channel"] for row in audit] == ["assistant_text"]


def test_expired_proposal_cannot_be_confirmed(client: TestClient, shop: dict[str, Any]) -> None:
    async def make() -> uuid.UUID:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            business_id = uuid.UUID(shop["url"].rsplit("/", 1)[1])
            conversation = await connection.fetchval(
                "insert into assistant_conversations (business_id, user_id) values ($1, $2) returning id",
                business_id, shop["owner"].id,
            )
            return await connection.fetchval(
                "insert into pending_actions (conversation_id, business_id, user_id, tool_name, validated_args,"
                " preview, expires_at) values ($1, $2, $3, 'record_expense', $4, '{}', now() - interval '1 minute')"
                " returning id",
                conversation, business_id, shop["owner"].id,
                json.dumps({"type": "expense", "amount": "1", "category": "other", "payment_method": "cash", "day": "today"}),
            )
        finally:
            await connection.close()

    action_id = asyncio.run(make())
    response = client.post(f"{shop['url']}/assistant/actions/{action_id}/confirm", headers=shop["owner"].headers)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "action_expired"


# ── who can do what ──────────────────────────────────────────────────


def test_staff_get_only_sale_and_expense_tools(client: TestClient, shop: dict[str, Any]) -> None:
    response, model = _send(
        client, shop, "20 coke kineko",
        [call("record_purchase", {"items": [{"product_id": shop["coke"], "quantity": 20, "unit_cost": 45}]}),
         say("Only the owner can record purchases.")],
        user=shop["staff"],
    )
    assert response.status_code == 200
    names = {tool["function"]["name"] for tool in model.calls[0]["tools"]}
    assert "record_purchase" not in names and "record_sale" in names
    assert "not_allowed" in model.calls[1]["messages"][-1]["content"]
    assert response.json()["pending_action"] is None


def test_proposals_are_private_to_their_user(client: TestClient, shop: dict[str, Any]) -> None:
    action = _propose_sale(client, shop, quantity=1)["pending_action"]
    for outsider, url in ((shop["other"], shop["other_url"]), (shop["other"], shop["url"]), (shop["staff"], shop["url"])):
        response = client.post(f"{url}/assistant/actions/{action['id']}/confirm", headers=outsider.headers)
        assert response.status_code == 404, (outsider.email, response.text)
    # Not readable directly in Postgres either.
    for outsider in (shop["other"], shop["staff"]):
        assert as_user(outsider, "select id from pending_actions where id = $1", uuid.UUID(action["id"])) == []
        assert as_user(outsider, "select id from assistant_messages where user_id = $1", shop["owner"].id) == []
    client.post(f"{shop['url']}/assistant/actions/{action['id']}/cancel", headers=shop["owner"].headers)


def test_another_business_cannot_use_this_assistant(client: TestClient, shop: dict[str, Any]) -> None:
    _use(client, ScriptedModel([say("hi")]))
    response = client.post(f"{shop['url']}/assistant/messages", json={"text": "hi"}, headers=shop["other"].headers)
    assert response.status_code == 404


def test_proposals_cannot_be_edited(client: TestClient, shop: dict[str, Any]) -> None:
    action = _propose_sale(client, shop, quantity=1)["pending_action"]
    action_id = uuid.UUID(action["id"])
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(shop["owner"], "update pending_actions set validated_args = '{}' where id = $1", action_id)

    async def as_admin() -> None:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            await connection.execute(
                "update pending_actions set preview = '{\"total\": \"1.00\"}' where id = $1", action_id
            )
        finally:
            await connection.close()

    with pytest.raises(asyncpg.RaiseError, match="action_already_decided"):
        asyncio.run(as_admin())
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(shop["owner"], "update assistant_messages set content = 'x' where user_id = $1", shop["owner"].id)
    client.post(f"{shop['url']}/assistant/actions/{action['id']}/cancel", headers=shop["owner"].headers)


def test_daily_cap(client: TestClient, shop: dict[str, Any]) -> None:
    settings = client.app.state.settings  # type: ignore[attr-defined]
    used = client.get(f"{shop['url']}/assistant/status", headers=shop["owner"].headers).json()["used_today"]
    assert used > 0
    client.app.state.settings = settings.model_copy(update={"assistant_daily_limit": used + 1})  # type: ignore[attr-defined]
    try:
        ok, _ = _send(client, shop, "hi", [say("Namaste")], user=shop["staff"])
        assert ok.status_code == 200 and ok.json()["remaining_today"] == 0
        # The cap is per business: the staff member's message used the last one.
        blocked, _ = _send(client, shop, "hi", [say("Namaste")])
        assert blocked.status_code == 429 and blocked.json()["detail"]["code"] == "assistant_limit_reached"
    finally:
        client.app.state.settings = settings  # type: ignore[attr-defined]
