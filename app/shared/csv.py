from config.business import ACTIVE_SCENARIO

from app.shared.formatting import to_business_display


def generate_csv(subscribers: list, include_operator: bool = False) -> str:
    lines = []

    if include_operator:
        lines.append(ACTIVE_SCENARIO.text("csv.header_with_operator"))
    else:
        lines.append(ACTIVE_SCENARIO.text("csv.header"))

    for s in subscribers:
        operator_name = s.get("operator_username", "") or s.get("operator_first_name", "") or ""
        name = s.get("name", "")
        phone = s.get("phone", "")
        address = s.get("address", "")
        description = (s.get("description") or "").replace(";", ",").replace("\n", " ")
        status = s.get("status", "")
        last_result = s.get("last_result", "")
        call_count = s.get("call_count", "1")
        created = to_business_display(s.get("created_at")).strftime("%d.%m.%Y %H:%M") if s.get("created_at") else ""
        closed = to_business_display(s.get("closed_at")).strftime("%d.%m.%Y %H:%M") if s.get("closed_at") else ""
        close_reason = s.get("close_reason", "")

        if include_operator:
            lines.append(f"{operator_name};{name};{phone};{address};{description};{status};{last_result};{call_count};{created};{closed};{close_reason}")
        else:
            lines.append(f"{s.get('id', '')};{name};{phone};{address};{description};{status};{last_result};{call_count};{created};{closed};{close_reason}")

    return "\n".join(lines)
