import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import pandas as pd
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.io as pio
import folium
from branca.colormap import LinearColormap
from dotenv import load_dotenv

BASE_URL = "https://api.openweathermap.org/data/2.5"
DASHBOARD_CITIES = ["Moscow,RU", "Saint Petersburg,RU", "Kazan,RU"]
MAP_CITIES = [
    "Murmansk,RU", "Saint Petersburg,RU", "Moscow,RU", "Kazan,RU",
    "Novosibirsk,RU", "Yakutsk,RU", "Vladivostok,RU", "Sochi,RU",
]
OUT = Path("results")
OUT.mkdir(exist_ok=True)
pio.renderers.default = "browser"


def get_api_key():
    load_dotenv()
    key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    if not key or key == "ВСТАВЬТЕ_СЮДА_СВОЙ_API_КЛЮЧ":
        print("Не найден API-ключ. Откройте .env и заполните OPENWEATHER_API_KEY.")
        sys.exit(1)
    return key


def fetch_weather(city, api_key):
    params = {"q": city, "appid": api_key, "units": "metric", "lang": "ru"}
    try:
        response = requests.get(f"{BASE_URL}/weather", params=params, timeout=20)
        if response.status_code == 401:
            raise RuntimeError("401: ключ неверный или ещё не активирован. Подождите и проверьте .env.")
        if response.status_code == 404:
            raise RuntimeError(f"404: город не найден: {city}")
        if response.status_code == 429:
            raise RuntimeError("429: превышен лимит запросов OpenWeatherMap.")
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        print(f"Тайм-аут при запросе для {city}.")
    except requests.exceptions.ConnectionError:
        print(f"Нет соединения с интернетом при запросе для {city}.")
    except requests.exceptions.HTTPError as exc:
        print(f"HTTP-ошибка для {city}: {exc}")
    except RuntimeError as exc:
        print(f"Ошибка API для {city}: {exc}")
    except requests.exceptions.RequestException as exc:
        print(f"Ошибка запроса для {city}: {exc}")
    return None


def task1_dashboard(api_key):
    print("\n=== ЗАДАНИЕ 1. СРАВНИТЕЛЬНЫЙ ПОГОДНЫЙ ДАШБОРД ===")
    rows = []
    for city in DASHBOARD_CITIES:
        data = fetch_weather(city, api_key)
        if not data:
            continue
        rows.append({
            "city": data.get("name", city.split(",")[0]),
            "temp": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "description": data["weather"][0]["description"],
        })
        print(f"Получено: {rows[-1]['city']} — {rows[-1]['temp']} °C")

    if not rows:
        print("Нет данных для построения дашборда.")
        return

    df = pd.DataFrame(rows, columns=["city", "temp", "feels_like", "humidity", "description"])
    df.to_csv(OUT / "weather_dashboard.csv", index=False, encoding="utf-8-sig")
    print("\nТаблица погоды:\n", df.to_string(index=False))

    fig, ax = plt.subplots(figsize=(9, max(3.5, len(df) * 0.8)))
    bars = ax.barh(df["city"], df["temp"])
    ax.set_xlabel("Температура, °C")
    ax.set_ylabel("Город")
    ax.set_title("Текущая температура в трёх городах")
    ax.grid(axis="x", alpha=0.25)
    ax.bar_label(bars, fmt="%.1f °C", padding=4)
    fig.tight_layout()
    fig.savefig(OUT / "temperature_dashboard.png", dpi=160)
    plt.close(fig)
    print(f"Сохранено: {OUT / 'weather_dashboard.csv'} и temperature_dashboard.png")


def task2_maps(api_key):
    print("\n=== ЗАДАНИЕ 2. КАРТА ТЕМПЕРАТУР В ГОРОДАХ ===")
    rows = []
    for city in MAP_CITIES:
        data = fetch_weather(city, api_key)
        if not data:
            continue
        rows.append({
            "city": data.get("name", city.split(",")[0]),
            "lat": data["coord"]["lat"],
            "lon": data["coord"]["lon"],
            "temp": data["main"]["temp"],
            "wind_speed": data.get("wind", {}).get("speed", 0),
            "humidity": data["main"].get("humidity", 0),
            "timezone": data.get("timezone", 0),
            "dt": data.get("dt"),
        })
        print(f"Получено: {rows[-1]['city']} — {rows[-1]['temp']} °C")

    if not rows:
        print("Нет данных для построения карт.")
        return

    df = pd.DataFrame(rows, columns=[
        "city", "lat", "lon", "temp", "wind_speed", "humidity", "timezone", "dt"
    ])
    df.to_csv(OUT / "temperature_map_data.csv", index=False, encoding="utf-8-sig")
    print("\nДанные карты:\n", df[["city", "lat", "lon", "temp", "wind_speed", "humidity"]].to_string(index=False))

    # Plotly: координаты получены из API; размер маркера кодирует скорость ветра.
    fig = px.scatter_geo(
        df, lat="lat", lon="lon", color="temp", size="wind_speed",
        size_max=20, hover_name="city", text="city",
        color_continuous_scale="RdYlBu_r", color_continuous_midpoint=0,
        title="Текущая температура в городах России",
        hover_data={"temp": ":.1f", "wind_speed": ":.1f", "humidity": True,
                    "lat": False, "lon": False, "timezone": False, "dt": False},
    )
    fig.update_traces(
        marker=dict(line=dict(width=1, color="black")),
        textposition="top center",
    )
    fig.update_geos(fitbounds="locations", showcountries=True, showland=True)
    fig.update_layout(coloraxis_colorbar=dict(title="Температура, °C"))
    fig.write_html(OUT / "temperature_map.html", include_plotlyjs=True)
    print(f"Сохранена интерактивная карта: {OUT / 'temperature_map.html'}")

    # Folium: альтернативная карта с собственной линейной цветовой шкалой.
    min_temp = float(df["temp"].min())
    max_temp = float(df["temp"].max())
    if min_temp == max_temp:
        max_temp = min_temp + 0.1
    cmap = LinearColormap(
        colors=["#313695", "#74add1", "#ffffbf", "#f46d43", "#a50026"],
        vmin=min_temp, vmax=max_temp,
        caption="Температура, °C",
    )
    center = [float(df["lat"].mean()), float(df["lon"].mean())]
    fmap = folium.Map(location=center, zoom_start=3, tiles="OpenStreetMap")
    for _, row in df.iterrows():
        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=8,
            color="#222222",
            weight=1,
            fill=True,
            fill_color=cmap(row["temp"]),
            fill_opacity=0.9,
            popup=(f"{row['city']}<br>Температура: {row['temp']:.1f} °C"
                   f"<br>Ветер: {row['wind_speed']:.1f} м/с"
                   f"<br>Влажность: {row['humidity']}%"),
            tooltip=f"{row['city']}: {row['temp']:.1f} °C",
        ).add_to(fmap)
    cmap.add_to(fmap)
    fmap.fit_bounds([[df["lat"].min(), df["lon"].min()],
                     [df["lat"].max(), df["lon"].max()]])
    fmap.save(str(OUT / "temperature_map_folium.html"))
    print(f"Сохранена карта Folium: {OUT / 'temperature_map_folium.html'}")

    write_analysis(df)
    task_extra_forecast(api_key)


def write_analysis(df):
    """Сформировать письменные ответы; фактические сравнения опираются на полученные данные."""
    by_city = {str(r["city"]).casefold(): r for _, r in df.iterrows()}
    def find(name):
        for city, row in by_city.items():
            if name.casefold() in city:
                return row
        return None

    moscow, novosibirsk = find("Moscow"), find("Novosibirsk")
    sochi, vladivostok = find("Sochi"), find("Vladivostok")
    lines = [
        "# Анализ результатов карты температур",
        "",
        "Данные получены из OpenWeatherMap в момент выполнения программы. "
        "Температуры являются текущими показаниями API, а не климатическими средними.",
        "",
        "## 1. Широтный градиент",
        "В общем случае южные территории получают больше солнечной энергии, поэтому "
        "часто оказываются теплее северных. Однако на карте текущей погоды градиент "
        "не обязан соблюдаться для каждой пары городов: влияют воздушные массы, "
        "циклоны, ветер, облачность, рельеф и сезон.",
        "",
    ]
    if moscow is not None and novosibirsk is not None:
        delta = float(moscow["temp"] - novosibirsk["temp"])
        lines += [
            "## 2. Москва и Новосибирск",
            f"По полученным данным: Москва — {moscow['temp']:.1f} °C, "
            f"Новосибирск — {novosibirsk['temp']:.1f} °C. "
            f"Разница (Москва минус Новосибирск) составляет {delta:+.1f} °C.",
            "Города находятся примерно на близких широтах, но климат различается. "
            "Новосибирск расположен глубже внутри материка: континентальность обычно "
            "усиливает сезонные и суточные колебания температуры. Москва сильнее "
            "испытывает влияние атлантических воздушных масс, смягчающих климат.",
            "",
        ]
    else:
        lines += ["## 2. Москва и Новосибирск", "Сравнение невозможно: не удалось получить данные для обоих городов.", ""]
    if sochi is not None and vladivostok is not None:
        delta = float(sochi["temp"] - vladivostok["temp"])
        lines += [
            "## 3. Сочи и Владивосток",
            f"По полученным данным: Сочи — {sochi['temp']:.1f} °C, "
            f"Владивосток — {vladivostok['temp']:.1f} °C. "
            f"Разница (Сочи минус Владивосток) составляет {delta:+.1f} °C.",
            "Оба города расположены на юге России, но находятся у разных морей. "
            "На климат Сочи влияет Чёрное море и близость Кавказа; Владивосток "
            "испытывает муссонное влияние Тихого океана. Поэтому одинаковая широта "
            "не означает одинаковую текущую температуру или климат.",
            "",
        ]
    else:
        lines += ["## 3. Сочи и Владивосток", "Сравнение невозможно: не удалось получить данные для обоих городов.", ""]
    lines += [
        "## 4. Влияние местного времени",
        "Запросы выполняются почти одновременно по UTC, но города находятся в разных "
        "часовых поясах. В одном городе может быть день, а в другом ночь. Из-за "
        "суточного нагрева и охлаждения поверхности это влияет на температуру и "
        "может искажать прямое сравнение. Для более корректного сравнения нужно "
        "учитывать местное время и сопоставлять измерения, сделанные в одинаковые "
        "местные часы, либо использовать среднесуточные значения.",
        "",
        "## 5. Дополнительный визуальный канал",
        "Размер маркера на карте Plotly пропорционален скорости ветра. Цвет показывает "
        "температуру, а размер — ветер. Третий визуальный канал позволяет одновременно "
        "сравнивать несколько погодных характеристик, не перегружая карту текстовыми "
        "подписями. Следует помнить, что скорость ветра в API указана в м/с.",
        "",
        "## 6. Plotly и Folium",
        "Plotly удобен для интерактивного анализа числовых данных: цветовая шкала "
        "создаётся автоматически через color и color_continuous_scale, есть подсказки "
        "при наведении и удобное масштабирование. Folium строит карту на тайлах "
        "OpenStreetMap; CircleMarker позволяет гибко настраивать маркеры и всплывающие "
        "окна. В примере для Folium цветовая шкала создаётся отдельно через "
        "branca.colormap.LinearColormap и применяется к каждому маркеру.",
        "",
    ]
    (OUT / "answers.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Сохранены письменные ответы: {OUT / 'answers.md'}")


def task_extra_forecast(api_key):
    """Дополнительное задание: прогноз на завтра для Москвы."""
    print("\n=== ДОПОЛНИТЕЛЬНО. ПРОГНОЗ НА ЗАВТРА ДЛЯ МОСКВЫ ===")
    city = "Moscow,RU"
    params = {"q": city, "appid": api_key, "units": "metric", "lang": "ru"}
    try:
        response = requests.get(f"{BASE_URL}/forecast", params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
        offset = int(data["city"].get("timezone", 0))
        now_local = datetime.now(timezone.utc) + timedelta(seconds=offset)
        tomorrow = (now_local.date() + timedelta(days=1))
        records = []
        for item in data.get("list", []):
            local_dt = datetime.fromtimestamp(item["dt"], timezone.utc) + timedelta(seconds=offset)
            if local_dt.date() == tomorrow:
                records.append({"time": local_dt.strftime("%H:%M"), "temp": item["main"]["temp"]})
        if not records:
            print("Прогноз на завтрашний местный день пока отсутствует в ответе API.")
            return
        fdf = pd.DataFrame(records)
        fdf.to_csv(OUT / "moscow_tomorrow_forecast.csv", index=False, encoding="utf-8-sig")
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.plot(fdf["time"], fdf["temp"], marker="o")
        ax.set_title("Прогноз температуры в Москве на завтра")
        ax.set_xlabel("Местное время")
        ax.set_ylabel("Температура, °C")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(OUT / "moscow_tomorrow_forecast.png", dpi=160)
        plt.close(fig)
        print("Прогноз сохранён в CSV и PNG.")
    except requests.exceptions.RequestException as exc:
        print(f"Не удалось получить прогноз: {exc}")


def main():
    print("Практическая работа: OpenWeatherMap API")
    api_key = get_api_key()
    task1_dashboard(api_key)
    task2_maps(api_key)
    print("\nГотово. Все созданные файлы находятся в папке results.")


if __name__ == "__main__":
    main()
