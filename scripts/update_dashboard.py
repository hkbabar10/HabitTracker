"""Render HabitTracker's README dashboard and SVG using the standard library."""

import calendar
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
DAY = timedelta(days=1)
WEEK = timedelta(days=7)
START = "<!-- dashboard:start -->"
END = "<!-- dashboard:end -->"
COLORS = ("#30363d", "#af4d17", "#f0782b", "#ffb366")


def read_json(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def parse_date(value):
    day = date.fromisoformat(value)
    if value != day.isoformat():
        raise ValueError(f"Use YYYY-MM-DD for {value!r}.")
    return day


def load_days(entries, today):
    days = {}
    if not isinstance(entries, list):
        raise ValueError("days must be an array.")
    for entry in entries:
        day = parse_date(entry["date"])
        if day in days or day > today:
            raise ValueError(f"Duplicate or future date: {day}.")
        workouts = entry["workouts"]
        if not isinstance(workouts, list) or any(
            not isinstance(item, str) or not item.strip() for item in workouts
        ):
            raise ValueError(f"{day}: workouts must be an array of nonempty strings.")
        calories = entry.get("calories")
        if calories is not None and (type(calories) is not int or calories < 0):
            raise ValueError(f"{day}: calories must be a nonnegative integer or null.")
        days[day] = (workouts, calories)
    return days


def monday(day):
    return day - day.weekday() * DAY


def render_heatmap(first, today, days, demo):
    left = monday(first)
    cols = (today - left).days // 7 + 1
    title = "Demo gym activity" if demo else "Gym activity"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 850 200" '
        f'role="img" aria-labelledby="title description">',
        f'<title id="title">{title}</title>',
        f'<desc id="description">{first} through {today}. Weeks run left to right. '
        'Orange shades represent one, two, and three or more gym sessions.</desc>',
        '<rect width="850" height="200" rx="14" fill="#161b22"/>',
        '<g font-family="system-ui,sans-serif" fill="#c9d1d9" font-size="11">',
        f'<text x="19" y="26" font-size="16" font-weight="700" fill="#f0f6fc">{title}</text>',
        f'<text x="830" y="25" text-anchor="end">{first} to {today}</text>',
    ]
    for row, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        parts.append(f'<text x="19" y="{66 + row * 14}">{label}</text>')
    month = left.month
    for col in range(cols):
        week = left + col * WEEK
        x = 58 + col * 14
        if week.month != month or (col == 0 and (week + WEEK).month == month):
            parts.append(f'<text x="{x}" y="48">{calendar.month_abbr[week.month]}</text>')
            month = week.month
        for row in range(7):
            day = week + row * DAY
            if first <= day <= today:
                workouts, calories = days.get(day, ([], None))
                count = len(workouts)
                session_unit = "session" if count == 1 else "sessions"
                label = f"{day} · {count} {session_unit}"
                if calories is not None:
                    label += f" · {calories:,} kcal"
                parts.append(
                    f'<rect x="{x}" y="{57 + row * 14}" width="11" height="11" rx="2" '
                    f'fill="{COLORS[min(count, 3)]}"><title>{label}</title></rect>'
                )
    for index, (color, label) in enumerate(zip(COLORS, ("0", "1", "2", "3+ sessions"))):
        x = 58 + index * 45
        parts.append(f'<rect x="{x}" y="169" width="11" height="11" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{x + 16}" y="179">{label}</text>')
    parts.extend(("</g>", "</svg>"))
    return "\n".join(parts) + "\n"


def workout_text(value):
    # Numeric entities keep user-entered punctuation literal inside Markdown tables.
    return "".join(
        char if char.isalnum() or char == " " else f"&#{ord(char)};"
        for char in " ".join(value.split())
    )


def render_dashboard(first, today, days, demo, target, calorie_goal):
    gym_days = {day for day, (workouts, _) in days.items() if workouts}
    week = monday(today)
    week_count = sum(week <= day <= today for day in gym_days)
    streak = int(week_count >= target)
    previous = week - WEEK
    first_gym_day = min(gym_days, default=week)
    while previous + WEEK > first_gym_day:
        if sum(previous + index * DAY in gym_days for index in range(7)) < target:
            break
        streak += 1
        previous -= WEEK

    streak_unit = "week" if streak == 1 else "weeks"
    recent_count = sum(today - 27 * DAY <= day <= today for day in gym_days)
    year_count = sum(first <= day <= today for day in gym_days)
    filled = min(week_count, target)
    bar = "🟧" * filled + "⬜" * (target - filled)
    mode = (
        "**Demo mode** · Fictional workouts and calories. [Start your own log](#log-a-day)."
        if demo else "**Personal mode** · Showing entries from your gym log."
    )
    lines = [
        mode, "",
        "![Orange gym heatmap across 52 weeks. Dark cells have zero sessions. "
        "Brighter orange means more sessions.](assets/gym-heatmap.svg)", "",
        f"**{first} → {today}** · 52 weeks · "
        "**0** unlogged or rest day · **1 / 2 / 3+** gym sessions", "",
        "| This week | Last 28 days | Last 52 weeks | Weekly goal streak |",
        "| :--- | ---: | ---: | ---: |",
        f"| {bar} {week_count}/{target} gym days | {recent_count} gym days | "
        f"{year_count} gym days | {streak} {streak_unit} |", "",
        "## Daily log", "",
    ]
    if not days:
        return "\n".join(lines + ["Your first entry will appear here. [Log a day](#log-a-day)."])

    dates = sorted(days, reverse=True)
    table = [
        "| Date | Workout | Calories |",
        "| --- | --- | ---: |",
    ]
    for day in dates:
        workouts, calories = days[day]
        description = "<br>".join(map(workout_text, workouts)) or "Rest day"
        intake = "—" if calories is None else f"{calories:,} kcal"
        if calories is not None and calorie_goal is not None:
            intake = f"{calories:,} / {calorie_goal:,} kcal"
        table.append(f"| {day} | {description} | {intake} |")
    lines.extend(table[:9])
    if len(dates) > 7:
        lines.extend([
            "", "<details>", f"<summary>Show {len(dates) - 7} older entries</summary>", "",
            *table[:2], *table[9:], "", "</details>",
        ])
    return "\n".join(lines)


def main():
    settings = read_json("settings.json")
    mode = settings["mode"]
    if mode not in ("demo", "personal"):
        raise ValueError("mode must be demo or personal.")
    target = settings["weekly_gym_days"]
    if type(target) is not int or not 1 <= target <= 7:
        raise ValueError("weekly_gym_days must be an integer from 1 to 7.")
    calorie_goal = settings["daily_calorie_goal"]
    if calorie_goal is not None and (type(calorie_goal) is not int or calorie_goal < 1):
        raise ValueError("daily_calorie_goal must be a positive integer or null.")
    timezone = ZoneInfo(settings["timezone"])
    demo = mode == "demo"
    data = read_json("demo-logs.json" if demo else "logs.json")
    today = parse_date(data["as_of"]) if demo else datetime.now(timezone).date()
    days = load_days(data["days"], today)
    first = today - (52 * 7 - 1) * DAY

    readme_file = ROOT / "README.md"
    readme = readme_file.read_text(encoding="utf-8")
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(START) > readme.index(END):
        raise ValueError("README.md must contain one ordered pair of dashboard markers.")
    before, rest = readme.split(START)
    _, after = rest.split(END)
    dashboard = render_dashboard(first, today, days, demo, target, calorie_goal)
    svg = render_heatmap(first, today, days, demo)
    readme_file.write_text(f"{before}{START}\n{dashboard}\n{END}{after}", encoding="utf-8")
    (ROOT / "assets" / "gym-heatmap.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, ZoneInfoNotFoundError) as error:
        sys.exit(f"Dashboard update failed: {error}")
