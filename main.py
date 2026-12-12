import asyncio
import json
import math
import os
import random
import time
from typing import List, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import Column, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# --- App Initialization ---
app = FastAPI(title="PulseAlpha AI Live Trading Engine", version="2.1.0")

# --- Database Setup (SQLite) ---
DATABASE_URL = "sqlite:///./pulsealpha.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    tier = Column(String, default="free")


class Backtest(Base):
    __tablename__ = "backtests"
    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, index=True, nullable=True)
    symbol = Column(String, index=True)
    strategy = Column(String)
    timeframe = Column(String, default="1m")
    win_rate = Column(Float)
    profit_factor = Column(Float)
    net_pnl = Column(Float)
    trades_count = Column(Integer)
    created_at = Column(String)


Base.metadata.create_all(bind=engine)


# --- Pydantic Models ---
class AuthRequest(BaseModel):
    email: Optional[str] = None
    username: Optional[str] = None
    password: str


class RiskRequest(BaseModel):
    account_size: float
    risk_percent: float
    entry_price: float
    stop_loss: float


class BacktestCreateRequest(BaseModel):
    symbol: str = "BTC/USD"
    strategy: str = "Liquidity Sweep + Momentum"
    timeframe: str = "1m"
    capital: float = 10000.0


# --- Helper Functions ---
def _resolve_identifier(req: AuthRequest) -> str:
    return (req.email or req.username or "").strip().lower()


def _extract_user_email_from_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    token = authorization.replace("Bearer ", "").strip()
    if not token.startswith("pulse-token-"):
        return None
    try:
        user_id = int(token.replace("pulse-token-", "", 1))
    except ValueError:
        return None

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        return user.email if user else None
    finally:
        db.close()


def _base_price_for_symbol(symbol: str) -> float:
    s = symbol.upper()
    if "ETH" in s:
        return 2410.0
    if "SOL" in s:
        return 168.5
    return 68220.0


def _generate_candles(symbol: str = "BTC/USD", count: int = 80) -> List[dict]:
    now = int(time.time())
    start_ts = (now // 60 - count) * 60
    price = _base_price_for_symbol(symbol)
    volatility = price * 0.0012
    candles = []

    for i in range(count):
        ts = start_ts + i * 60
        open_p = round(price, 2)
        drift = math.sin(i * 0.22) * volatility * 0.5 + random.uniform(-volatility, volatility)
        close_p = round(max(1.0, open_p + drift), 2)
        wick_up = random.uniform(0.1, 0.9) * volatility
        wick_dn = random.uniform(0.1, 0.9) * volatility
        high_p = round(max(open_p, close_p) + wick_up, 2)
        low_p = round(max(0.5, min(open_p, close_p) - wick_dn), 2)
        candles.append({
            "time": ts,
            "open": open_p,
            "high": high_p,
            "low": low_p,
            "close": close_p,
            "volume": round(random.uniform(18.0, 95.0), 2),
        })
        price = close_p

    return candles


# --- Routes ---
@app.get("/")
def serve_index():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return FileResponse(os.path.join(base_dir, "index.html"))


@app.post("/api/signup")
def signup_user(req: AuthRequest):
    email = _resolve_identifier(req)
    if not email or not req.password:
        raise HTTPException(status_code=400, detail="Username/email and password are required.")

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            raise HTTPException(status_code=400, detail="Account already exists. Try logging in.")

        user = User(email=email, hashed_password=req.password, tier="free")
        db.add(user)
        db.commit()
        db.refresh(user)
        return {
            "access_token": f"pulse-token-{user.id}",
            "token_type": "bearer",
            "username": user.email,
            "tier": user.tier,
        }
    finally:
        db.close()


@app.post("/api/login")
def login_user(req: AuthRequest):
    email = _resolve_identifier(req)
    if not email or not req.password:
        raise HTTPException(status_code=400, detail="Username/email and password are required.")

    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.email == email,
            User.hashed_password == req.password,
        ).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        return {
            "access_token": f"pulse-token-{user.id}",
            "token_type": "bearer",
            "username": user.email,
            "tier": user.tier,
        }
    finally:
        db.close()


@app.get("/api/history")
def get_history(symbol: str = "BTC/USD", limit: int = 80):
    candles = _generate_candles(symbol=symbol, count=max(20, min(limit, 300)))
    last_close = candles[-1]["close"] if candles else _base_price_for_symbol(symbol)
    return {
        "symbol": symbol,
        "last_price": last_close,
        "volume_24h": round(random.uniform(1450.0, 2250.0), 2),
        "candles": candles,
    }


@app.get("/api/signals")
def get_signals():
    btc_base = 68220.0 + random.uniform(-120, 120)
    eth_base = 2410.0 + random.uniform(-18, 18)
    sol_base = 168.5 + random.uniform(-2.5, 2.5)
    return {
        "signals": [
            {
                "symbol": "BTCUSD",
                "setup": "Liquidity Sweep",
                "action": "BUY" if random.random() > 0.4 else "SELL",
                "confidence": f"{random.randint(84, 94)}%",
                "target": round(btc_base * 1.008, 2),
            },
            {
                "symbol": "ETHUSD",
                "setup": "Breakout Retest",
                "action": "BUY" if random.random() > 0.35 else "SELL",
                "confidence": f"{random.randint(82, 93)}%",
                "target": round(eth_base * 1.011, 2),
            },
            {
                "symbol": "SOLUSD",
                "setup": "Range Reversal",
                "action": "BUY" if random.random() > 0.45 else "SELL",
                "confidence": f"{random.randint(85, 96)}%",
                "target": round(sol_base * 1.015, 2),
            },
        ]
    }


@app.post("/api/risk-calc")
def calculate_risk(req: RiskRequest):
    if req.account_size <= 0 or req.risk_percent <= 0:
        raise HTTPException(status_code=400, detail="Account size and risk % must be greater than 0.")
    stop_distance = abs(req.entry_price - req.stop_loss)
    if stop_distance <= 0:
        raise HTTPException(status_code=400, detail="Entry price and stop loss cannot be equal.")

    risk_amount = round(req.account_size * (req.risk_percent / 100.0), 2)
    position_size = round(risk_amount / stop_distance, 4)
    position_value = round(position_size * req.entry_price, 2)

    return {
        "risk_amount": risk_amount,
        "stop_distance": round(stop_distance, 4),
        "position_size": position_size,
        "position_value": position_value,
    }


@app.get("/api/backtests")
def list_backtests(authorization: Optional[str] = None):
    user_email = _extract_user_email_from_token(authorization)
    db = SessionLocal()
    try:
        query = db.query(Backtest)
        if user_email:
            query = query.filter(Backtest.user_email == user_email)
        items = query.order_by(Backtest.id.desc()).all()
        return {
            "backtests": [
                {
                    "id": b.id,
                    "symbol": b.symbol,
                    "strategy": b.strategy,
                    "timeframe": b.timeframe,
                    "win_rate": b.win_rate,
                    "profit_factor": b.profit_factor,
                    "net_pnl": b.net_pnl,
                    "trades_count": b.trades_count,
                    "created_at": b.created_at,
                }
                for b in items
            ]
        }
    finally:
        db.close()


@app.post("/api/backtests")
def create_backtest(req: BacktestCreateRequest, authorization: Optional[str] = None):
    user_email = _extract_user_email_from_token(authorization)
    trades_count = random.randint(24, 85)
    win_rate = round(random.uniform(54.0, 72.5), 1)
    profit_factor = round(random.uniform(1.35, 2.45), 2)
    net_pnl = round(req.capital * random.uniform(-0.04, 0.16), 2)
    created_at = time.strftime("%Y-%m-%d %H:%M:%S")

    db = SessionLocal()
    try:
        record = Backtest(
            user_email=user_email,
            symbol=req.symbol,
            strategy=req.strategy,
            timeframe=req.timeframe,
            win_rate=win_rate,
            profit_factor=profit_factor,
            net_pnl=net_pnl,
            trades_count=trades_count,
            created_at=created_at,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return {
            "id": record.id,
            "symbol": record.symbol,
            "strategy": record.strategy,
            "timeframe": record.timeframe,
            "win_rate": record.win_rate,
            "profit_factor": record.profit_factor,
            "net_pnl": record.net_pnl,
            "trades_count": record.trades_count,
            "created_at": record.created_at,
        }
    finally:
        db.close()


@app.delete("/api/backtests/{backtest_id}")
def delete_backtest(backtest_id: int):
    db = SessionLocal()
    try:
        record = db.query(Backtest).filter(Backtest.id == backtest_id).first()
        if not record:
            raise HTTPException(status_code=404, detail="Backtest not found.")
        db.delete(record)
        db.commit()
        return {"deleted": True, "id": backtest_id}
    finally:
        db.close()


@app.websocket("/ws/market")
async def market_stream(websocket: WebSocket):
    await websocket.accept()
    price = 68220.0
    volume_24h = 1739.27
    setups = [
        ("BULLISH MOMENTUM", "BUY", "91%"),
        ("BEARISH PULLBACK", "SELL", "88%"),
        ("LIQUIDITY SWEEP", "BUY", "93%"),
        ("VWAP REJECTION", "SELL", "87%"),
    ]
    try:
        while True:
            await asyncio.sleep(1.5)
            now = int(time.time())
            candle_ts = (now // 60) * 60
            delta = random.uniform(-35.0, 35.0)
            open_p = round(price, 2)
            close_p = round(max(100.0, open_p + delta), 2)
            high_p = round(max(open_p, close_p) + random.uniform(2.0, 22.0), 2)
            low_p = round(max(100.0, min(open_p, close_p) - random.uniform(2.0, 22.0)), 2)
            price = close_p
            volume_24h = round(max(500.0, volume_24h + random.uniform(-1.5, 2.2)), 2)
            regime, side, conf = random.choice(setups)

            await websocket.send_json({
                "symbol": "BTC/USD",
                "last_price": close_p,
                "volume_24h": volume_24h,
                "signal_label": f"SIGNAL: {regime} ({side} {conf})",
                "candle": {
                    "time": candle_ts,
                    "open": open_p,
                    "high": high_p,
                    "low": low_p,
                    "close": close_p,
                },
            })
    except WebSocketDisconnect:
        pass