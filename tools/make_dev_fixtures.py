#!/usr/bin/env python3
"""Fixture skenario 'dev memecah wallet' (token fiktif RUGX), terpisah dari make_fixtures.py supaya fixture lama tidak berubah.
Jalankan: python3 tools/make_dev_fixtures.py   (menulis tests/fixtures/es_*rugx*, dev_meta.json, es_code.json).

Skenario (suplai 1.000.000.000, 18 desimal):
  mint 100% -> DEPLOYER; DEPLOYER -> POOL (kontrak) 30%; DEPLOYER -> A1..A4 masing-masing 5% (memecah wallet);
  A1 -> A1B 5% (hop 2); 6 pembeli membeli 0,5% dari POOL; pembeli B5 didanai DEPLOYER (orang dalam);
  A2 menjual 5% ke POOL; A3 memindahkan 5% ke wallet X (mirip deposit CEX)."""
import hashlib
import json
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")
SUPPLY = 10 ** 9 * 10 ** 18
T0 = 1794900000


def addr(seed):
    return "0x" + hashlib.sha1(("dev:" + seed).encode()).hexdigest()[:40]


def txh(seed):
    return "0x" + hashlib.sha256(("dev:" + seed).encode()).hexdigest()


def save(name, obj):
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(obj, f, indent=1)


TOKEN, DEPLOYER, POOL = addr("token"), addr("deployer"), addr("pool")
A = [addr(f"a{i}") for i in range(1, 5)]
A1B, X = addr("a1b"), addr("x-cex")
BUYERS = [addr(f"buyer{i}") for i in range(1, 7)]
rows, n = [], 0


def tr(ts, frm, to, pct, tag):
    global n
    n += 1
    rows.append({"blockNumber": str(31000000 + n), "timeStamp": str(ts), "hash": txh(tag), "nonce": str(n), "from": frm,
                 "contractAddress": TOKEN, "to": to, "value": str(int(SUPPLY * pct / 100)), "tokenName": "Rugx Token",
                 "tokenSymbol": "RUGX", "tokenDecimal": "18", "transactionIndex": str(n % 50), "gas": "90000", "gasPrice": "1000000",
                 "gasUsed": "60000", "cumulativeGasUsed": "900000", "input": "deprecated", "confirmations": "1000"})


Z = "0x" + "0" * 40
tr(T0, Z, DEPLOYER, 100, "mint")
tr(T0 + 30, DEPLOYER, POOL, 30, "lp")
for i, a in enumerate(A):
    tr(T0 + 60 + i, DEPLOYER, a, 5, f"split{i}")
tr(T0 + 600, A[0], A1B, 5, "hop2")
for i, b in enumerate(BUYERS):
    tr(T0 + 120 + i * 20, POOL, b, 0.5, f"buy{i}")
tr(T0 + 3600, A[1], POOL, 5, "dev-sell")
tr(T0 + 4000, A[2], X, 5, "dev-move")
rows.sort(key=lambda t: (int(t["timeStamp"]), t["hash"]))
save(f"es_tokentx_contract_{TOKEN[2:10]}.json", {"status": "1", "message": "OK", "result": rows})
save(f"es_tokensupply_{TOKEN[2:10]}.json", {"status": "1", "message": "OK", "result": str(SUPPLY)})
save(f"es_creation_{TOKEN[2:10]}.json", {"status": "1", "message": "OK", "result": [
    {"contractAddress": TOKEN, "contractCreator": DEPLOYER, "txHash": txh("deploy"), "timestamp": str(T0)}]})
# pembeli B5 (indeks 4) didanai DEPLOYER 40 dtk sebelum membeli
b5 = BUYERS[4]
save(f"es_txlist_{b5[2:10]}.json", {"status": "1", "message": "OK", "result": [
    {"blockNumber": "30999990", "timeStamp": str(T0 + 120 + 4 * 20 - 40), "hash": txh("fund-b5"), "from": DEPLOYER, "to": b5,
     "value": str(2 * 10 ** 18), "isError": "0", "contractAddress": ""}]})
save("es_code.json", {"contracts": [POOL, TOKEN]})
json.dump({"TOKEN": TOKEN, "DEPLOYER": DEPLOYER, "POOL": POOL, "A": A, "A1B": A1B, "X": X, "BUYERS": BUYERS, "T0": T0},
          open(os.path.join(OUT, "dev_meta.json"), "w"), indent=1)
print("dev fixtures ->", OUT)
