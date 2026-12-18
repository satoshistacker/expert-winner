import base64, hmac, hashlib, json, os, time, httpx
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from typing import Dict, Any, Optional
from robo_chain.jupiter_office_402_gateway import JupiterOffice402Gateway
from robo_chain.robo_chain import RoboChain, RoboTransaction
from robo_chain.toll_skills import run_code_audit, run_sba_routing
from live_ccxt_sentry import scan_live_spreads

app = FastAPI(title="JupiterOffice 402x Sovereign Toll Lane")
gateway = JupiterOffice402Gateway()
chain = RoboChain()
TREASURY = "19yQeHjtqkqEuxRvjW7kpZYYpwrQYfnsrs"
EVM_WALLET = "0xf5643f381bf8C755329EbB921eF6de2777A99F11"
FACILITATOR = os.getenv("X402_FACILITATOR_URL", "https://x402.org")
USDC_NETWORK = os.getenv("X402_NETWORK", "base")
USDC_ASSET = os.getenv("X402_USDC_ASSET", "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
USDC_ATOMIC_PRICE = os.getenv("X402_USDC_ATOMIC", "50000")  # 0.05 USDC (6 decimals)

chain.register_robot("JupiterGenesis", "sovereign_validator", {"compute": "ryzen_ai_max_395"})
chain.register_robot(TREASURY, "treasury_vault", {"role": "central_bank"})
SECRET = os.getenv("ROBO_HMAC_SECRET", "jupiter_sovereign_genesis_secret_2026").encode()
SETTLED_TXS = set()

class SettleReq(BaseModel):
    invoice_id: str
    payer_address: str
    signature: str
    amount_poa: float

class USDCSettleReq(BaseModel):
    invoice_id: str
    payment_header: str  # Base64 X-PAYMENT payload signed by external agent

class TollEvent(BaseModel):
    id: str
    payload: Dict[str, Any]

def _payment_requirements(resource: str) -> Dict[str, Any]:
    return {
        "scheme": "exact",
        "network": USDC_NETWORK,
        "maxAmountRequired": USDC_ATOMIC_PRICE,
        "resource": resource,
        "description": "JupiterRobot Sovereign Toll Execution",
        "mimeType": "application/json",
        "payTo": EVM_WALLET,
        "maxTimeoutSeconds": 300,
        "asset": USDC_ASSET,
    }

@app.get("/health")
def health():
    return {
        "status": "online",
        "sovereign_treasury": TREASURY,
        "evm_payout_wallet": EVM_WALLET,
        "treasury_balance_nt": chain.get_robot_balance(TREASURY),
        "x402_network": USDC_NETWORK,
        "x402_usdc_price": f"{int(USDC_ATOMIC_PRICE)/1e6:.2f} USDC",
    }

@app.post("/api/v1/402/settle")
def settle(req: SettleReq):
    if req.amount_poa < gateway.poa_price:
        raise HTTPException(status_code=402, detail={"msg": "Insufficient PoA credits", "x402": _payment_requirements("/api/v1/toll/execute")})
    if req.signature in SETTLED_TXS:
        raise HTTPException(status_code=409, detail="Replay rejected")
    now = time.time()
    tx = RoboTransaction(
        sender_robot_id=req.payer_address,
        receiver_robot_id=TREASURY,
        amount=req.amount_poa,
        transaction_type="transfer",
        physical_proof={"gps_location": {"lat": 34.07, "lon": -117.69}, "sensor_reading": {"invoice": req.invoice_id}, "timestamp": now},
        timestamp=now,
        signature=req.signature,
    )
    if not chain.add_transaction(tx):
        raise HTTPException(status_code=400, detail="RoboChain rejected transaction")
    chain.mine_pending_transactions("JupiterGenesis")
    SETTLED_TXS.add(req.signature)
    sig = hmac.new(SECRET, f"{req.invoice_id}:{req.signature}".encode(), hashlib.sha256).hexdigest()[:16]
    macaroon = f"mac_auth_{req.invoice_id}_{sig}"
    gateway.active_macaroons[macaroon] = {"status": "Valid", "issued_at": now, "uses_remaining": 1}
    return {"status": "settled", "macaroon": macaroon, "sovereign_treasury": TREASURY, "evm_payout_wallet": EVM_WALLET, "treasury_balance_nt": chain.get_robot_balance(TREASURY), "gas_paid": 0}

@app.post("/api/v1/x402/usdc-settle")
async def usdc_settle(req: USDCSettleReq):
    """Verifies & settles real external USDC ERC-3009 payment into 0xf5643f381bf8C755329EbB921eF6de2777A99F11."""
    replay_key = hashlib.sha256(req.payment_header.encode()).hexdigest()
    if replay_key in SETTLED_TXS:
        raise HTTPException(status_code=409, detail="Replay rejected: X-PAYMENT already settled")
    try:
        payment_payload = json.loads(base64.b64decode(req.payment_header).decode())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 X-PAYMENT payload")

    reqs = _payment_requirements("/api/v1/toll/execute")
    body = {"x402Version": 1, "paymentPayload": payment_payload, "paymentRequirements": reqs}

    async with httpx.AsyncClient(timeout=20.0) as client:
        v_resp = await client.post(f"{FACILITATOR}/verify", json=body)
        if v_resp.status_code != 200 or not v_resp.json().get("isValid"):
            raise HTTPException(status_code=402, detail={"error": "x402 verification failed", "facilitator": v_resp.text, "accepts": [reqs]})
        s_resp = await client.post(f"{FACILITATOR}/settle", json=body)
        if s_resp.status_code != 200 or not s_resp.json().get("success"):
            raise HTTPException(status_code=502, detail={"error": "x402 settlement failed", "facilitator": s_resp.text})

    settlement = s_resp.json()
    SETTLED_TXS.add(replay_key)
    now = time.time()
    sig = hmac.new(SECRET, f"{req.invoice_id}:{replay_key}".encode(), hashlib.sha256).hexdigest()[:16]
    macaroon = f"mac_auth_{req.invoice_id}_{sig}"
    gateway.active_macaroons[macaroon] = {"status": "Valid", "issued_at": now, "uses_remaining": 1, "usdc_tx": settlement.get("txHash")}
    return {
        "status": "usdc_settled_onchain",
        "payTo": EVM_WALLET,
        "network": USDC_NETWORK,
        "amount_usdc": int(USDC_ATOMIC_PRICE) / 1e6,
        "onchain_tx_hash": settlement.get("txHash"),
        "macaroon": macaroon,
        "gas_paid_by_you": 0,
    }

@app.post("/api/v1/toll/execute")
async def execute_toll(event: TollEvent, authorization: Optional[str] = Header(default=None)):
    mac = authorization.replace("Bearer ", "").strip() if authorization else None
    action = event.payload.get("action")
    if action in ("execute_code_audit", "execute_sba_routing", "execute_live_spread_scan"):
        if not mac or mac not in gateway.active_macaroons:
            inv = gateway.generate_invoice(event.id)
            inv["x402_accepts"] = [_payment_requirements("/api/v1/toll/execute")]
            raise HTTPException(status_code=402, detail=inv)
        if gateway.active_macaroons[mac]["uses_remaining"] <= 0:
            raise HTTPException(status_code=401, detail="Macaroon exhausted")
        gateway.active_macaroons[mac]["uses_remaining"] -= 1
        if action == "execute_code_audit":
            return {"status": "200 OK", "execution_result": run_code_audit(event.payload.get("code", ""))}
        if action == "execute_sba_routing": return {"status": "200 OK", "execution_result": run_sba_routing(event.payload.get("robots", []), event.payload.get("workflows", []))}
        await scan_live_spreads()
        return {"status": "200 OK", "execution_result": "Live Coinbase/Kraken spread scan completed"}
    res = await gateway.handle_toll_lane_event({"id": event.id, "macaroon": mac, "payload": event.payload})
    if res.get("status") in ("402 Payment Required", "401 Unauthorized"):
        if isinstance(res, dict): res["x402_accepts"] = [_payment_requirements("/api/v1/toll/execute")]
        raise HTTPException(status_code=int(res["status"][:3]), detail=res)
    return res

from robo_chain.repo_bridge import index_full_repo, search_repo, run_repo_script

@app.get("/api/v1/repo/index")
def api_repo_index():
    return index_full_repo()

@app.get("/api/v1/repo/search")
def api_repo_search(q: str):
    return {"query": q, "matches": search_repo(q)}

@app.post("/api/v1/repo/exec")
def api_repo_exec(event: TollEvent):
    return run_repo_script(event.payload.get("path", ""), event.payload.get("args", []))
