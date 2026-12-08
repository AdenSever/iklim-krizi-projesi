import os
from datetime import date

import pandas as pd
import requests
from flask import Flask, render_template, request
from dotenv import load_dotenv
from google import genai

load_dotenv()

app = Flask(__name__)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


def get_coordinates(city):
    """Şehrin koordinatlarını bulur."""

    url = "https://geocoding-api.open-meteo.com/v1/search"

    response = requests.get(
        url,
        params={
            "name": city,
            "count": 1,
            "language": "en",
            "format": "json"
        },
        timeout=20
    )

    response.raise_for_status()
    results = response.json().get("results", [])

    if not results:
        raise ValueError("City not found. Please check the city name.")

    return results[0]


def get_weather(latitude, longitude, start_date, end_date):
    """Geçmiş sıcaklık ve yağış verilerini alır."""

    url = "https://archive-api.open-meteo.com/v1/archive"

    response = requests.get(
        url,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start_date,
            "end_date": end_date,
            "daily": "temperature_2m_mean,precipitation_sum",
            "timezone": "auto"
        },
        timeout=30
    )

    response.raise_for_status()
    data = response.json()

    daily = data.get("daily")

    if not daily or not daily.get("time"):
        raise ValueError("No weather data was found for these dates.")

    return pd.DataFrame({
        "date": daily["time"],
        "temperature": daily["temperature_2m_mean"],
        "rainfall": daily["precipitation_sum"]
    })


def analyze_with_gemini(city, start_date, end_date, average_temp,
                        total_rain, data_count):

    if not GEMINI_API_KEY:
        return "Gemini API key is missing. Add it to your .env file."

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
        You are a climate data assistant.

        Analyze the following historical weather data:

        City: {city}
        Period: {start_date} to {end_date}
        Number of daily records: {data_count}
        Average temperature: {average_temp:.1f} °C
        Total precipitation: {total_rain:.1f} mm

        Explain:
        1. What the temperature and rainfall values mean.
        2. Whether the period appears relatively warm, cold, wet or dry.
        3. What additional data would be needed to identify a long-term
           climate change trend.

        Important:
        Do not claim that this short period proves climate change.
        Explain the difference between weather and climate.
        Use simple language and keep the answer understandable.
        """

        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt
        )

        return response.text or "Gemini could not generate an analysis."

    except Exception as error:
        print("Gemini error:", error)
        return "AI analysis is temporarily unavailable."


@app.route("/", methods=["GET", "POST"])
def home():

    result = None
    error = None

    if request.method == "POST":
        print("FORM DATA RECEIVED:", request.form)

        city = request.form.get("city", "").strip()
        start_date = request.form.get("start_date", "")
        end_date = request.form.get("end_date", "")

        try:
            if not city or not start_date or not end_date:
                raise ValueError("Please fill in all fields.")

            start = date.fromisoformat(start_date)
            end = date.fromisoformat(end_date)

            if start > end:
                raise ValueError("Start date must be before end date.")

            if end > date.today():
                raise ValueError("Please select a date in the past.")

            location = get_coordinates(city)

            weather = get_weather(
                location["latitude"],
                location["longitude"],
                start_date,
                end_date
            )

            average_temp = weather["temperature"].mean()
            total_rain = weather["rainfall"].sum()

            analysis = analyze_with_gemini(
                location["name"],
                start_date,
                end_date,
                average_temp,
                total_rain,
                len(weather)
            )

            result = {
                "city": location["name"],
                "country": location.get("country", ""),
                "start_date": start_date,
                "end_date": end_date,
                "average_temp": round(average_temp, 1),
                "total_rain": round(total_rain, 1),
                "days": len(weather),
                "analysis": analysis,
                "records": weather.to_dict(orient="records")
            }

        except ValueError as exc:
            error = str(exc)

        except requests.RequestException:
            error = "Could not connect to the weather service. Try again."

        except Exception as exc:
            print("Application error:", exc)
            error = "Something went wrong. Please try again."

    return render_template(
        "index.html",
        result=result,
        error=error
    )


if __name__ == "__main__":
    print("CLIMATEWATCH APP STARTED")
    print("RUNNING FILE:", __file__)
    print("TEMPLATE FOLDER:", app.template_folder)

    app.run(debug=True)


