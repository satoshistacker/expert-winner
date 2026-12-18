import asyncio, ccxt.async_support as ccxt
from robo_chain.robo_arbitrage_contract import ASMLArbitrageContract

async def scan_live_spreads():
    cb, kr = ccxt.coinbase(), ccxt.kraken()
    contract = ASMLArbitrageContract()
    try:
        for pair in ["ETH/USD", "SOL/USD", "BTC/USD"]:
            t1, t2 = await asyncio.gather(cb.fetch_ticker(pair), kr.fetch_ticker(pair))
            p_a, p_b = float(t1["last"]), float(t2["last"])
            spread_pct = abs(p_b - p_a) / min(p_a, p_b) * 100
            res = contract.execute_402x_arbitrage(pair, {"exchange_a": p_a, "exchange_b": p_b, "volatility": 1.1, "noise_ratio": 0.00001}, "mac_auth_live")
            print(f"{pair:8s} | CB: ${p_a:,.2f} | KR: ${p_b:,.2f} | Spread: {spread_pct:.4f}% | {res}")
    finally:
        await asyncio.gather(cb.close(), kr.close())

if __name__ == "__main__":
    asyncio.run(scan_live_spreads())
