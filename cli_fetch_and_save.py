# cli_fetch_and_save.py
import asyncio
from pathlib import Path

from main import update_forecast, save_forecast_png

ROOT = Path(__file__).parent

async def main():
    await update_forecast()
    save_forecast_png()
    print("Forecast PNG saved at:", ROOT / "forecast.png")

if __name__ == "__main__":
    asyncio.run(main())
