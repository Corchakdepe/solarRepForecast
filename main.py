import json
from datetime import datetime, date
from pathlib import Path

import httpx
import plotly.graph_objects as go
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse

# ---- config ----
ROOT = Path(__file__).parent
JSON_PATH = ROOT / "forecast.json"
PNG_PATH = ROOT / "forecast.png"

LAT = 37.1586297
LON = -8.2582976
DEC = 13          # inclination
AZ = 0            # south
KWP = 3.64        # installed kWp

# cumulative Wh over day endpoint
FORECAST_URL = (
    f"https://api.forecast.solar/estimate/watthours/"
    f"{LAT}/{LON}/{DEC}/{AZ}/{KWP}"
)


# ---- data fetcher ----
async def update_forecast():
    async with httpx.AsyncClient() as client:
        r = await client.get(FORECAST_URL, timeout=10)
        if r.status_code == 429:
            raise HTTPException(
                status_code=503,
                detail="Forecast.Solar rate limit reached, try again later.",
            )
        r.raise_for_status()
        data = r.json()
    JSON_PATH.write_text(json.dumps(data))


def classify(power_w: float):
    if power_w < 500:
        return {"color": "#16a34a", "icon": "💡", "label": "lights"}
    elif power_w < 800:
        return {"color": "#eab308", "icon": "💡💧", "label": "lights + pump"}
    elif power_w < 1200:
        return {"color": "#16a34a", "icon": "💡💧", "label": "lights + pump"}
    elif power_w < 2000:
        return {"color": "#eab308", "icon": "🔥", "label": "boiler"}
    else:
        return {"color": "#16a34a", "icon": "🔥", "label": "boiler"}


def build_forecast_fig():
    if not JSON_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="forecast.json not found, fetch data first.",
        )

    data = json.loads(JSON_PATH.read_text())
    result = data["result"]  # cumulative Wh over the day

    # sort timestamps
    points = sorted(
        (
            (datetime.fromisoformat(ts.replace(" ", "T")), float(wh))
            for ts, wh in result.items()
        ),
        key=lambda x: x[0],
    )

    today = date.today()
    rows = []

    # convert cumulative Wh -> Wh per hour for today (production per hour)
    for i in range(1, len(points)):
        t_prev, wh_prev = points[i - 1]
        t_cur, wh_cur = points[i]

        if t_cur.date() != today:
            continue

        if t_cur.minute == 0:  # only full hours
            wh_period = wh_cur - wh_prev
            if wh_period < 0:
                wh_period = 0
            rows.append(
                {
                    "hour": t_cur.hour,
                    "power_w": wh_period,  # Wh per hour ≈ average W that hour
                }
            )

    if not rows:
        raise HTTPException(
            status_code=404,
            detail="No hourly production data for today.",
        )

    hours = [r["hour"] for r in rows]
    power = [r["power_w"] for r in rows]

    colors = []
    icons = []
    texts = []

    for p in power:
        c = classify(p)
        colors.append(c["color"])
        icons.append(c["icon"] if p >= 300 else "")
        texts.append(f"{int(p)} W")

    bar = go.Bar(
        x=hours,
        y=power,
        marker_color=colors,
        text=texts,
        textposition="outside",
        hovertemplate="Hora %{x}:00<br>%{y} W<extra></extra>",
    )

    icons_trace = go.Scatter(
        x=hours,
        y=[p * 1.15 + 50 for p in power],
        mode="text",
        text=icons,
        textfont=dict(size=14),
        hoverinfo="skip",
        showlegend=False,
    )

    fig = go.Figure(data=[bar, icons_trace])
    fig.update_layout(
        title="Solar production forecast (Hoje)",
        xaxis_title="Hora do dia",
        yaxis_title="Produção Estimada (W)",
        template="plotly_white",
        xaxis=dict(dtick=1),
        yaxis=dict(zeroline=True, rangemode="tozero"),
        uniformtext_minsize=10,
        uniformtext_mode="show",
    )
    return fig


def save_forecast_png():
    fig = build_forecast_fig()
    # requires: pip install -U "plotly[kaleido]"
    fig.write_image(str(PNG_PATH), format="png")
    return PNG_PATH


app = FastAPI()


@app.post("/solar/fetch")
async def fetch_now():
    await update_forecast()
    return {"status": "ok"}


@app.post("/solar/fetch-and-save")
async def fetch_and_save():
    await update_forecast()
    path = save_forecast_png()
    return {"status": "ok", "png_path": str(path)}


@app.get("/solar/forecast.html", response_class=HTMLResponse)
def solar_forecast_html():
    save_forecast_png()
    fig = build_forecast_fig()
    html = fig.to_html(full_html=True, include_plotlyjs="cdn")
    return HTMLResponse(content=html)


@app.get("/solar/forecast.png")
def solar_forecast_png():
    path = save_forecast_png()
    return FileResponse(path, media_type="image/png")
