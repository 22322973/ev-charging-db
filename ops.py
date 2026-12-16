from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import ceil

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from pymysql.err import DatabaseError

from db import one, query, transaction


PAGE_SIZE = 15


class Rejected(ValueError):
    """A validation or business-rule error safe to display in the interface."""


def field(name, label, type="text", value="", required=True, **attributes):
    if type == "select":
        empty_label = attributes.pop("empty_label", "Choose an option" if required else "None")
        attributes["options"] = [("", empty_label), *attributes["options"]]
    return dict(name=name, label=label, type=type, value=value if value is not None else "",
                required=required, **attributes)


def options(values):
    return [(value, value.replace("_", " ").capitalize()) for value in values]


def edit_fields(fields, row):
    for spec in fields:
        value = row.get(spec["name"])
        if value is None:
            value = ""
        elif isinstance(value, datetime) and spec["type"] == "datetime-local":
            value = value.isoformat(timespec="minutes")
        spec["value"] = value
    return fields


def choice_list(sql, args=()):
    return [(row["id"], row["label"]) for row in query(sql, args)]


def action(href, label, method="get", **kwargs):
    return dict(href=href, label=label, method=method, **kwargs)


def require_row(row):
    if row is None:
        abort(404)
    return row


def locked_row(cursor, sql, args=()):
    cursor.execute(sql, args)
    return require_row(cursor.fetchone())


def matched(cursor, sql, args=()):
    cursor.execute(sql, args)
    return cursor.fetchone() is not None


def mutate(endpoint, apply, message, **route_values):
    try:
        with transaction() as cursor:
            value = apply(cursor)
    except Rejected as error:
        flash(str(error), "danger")
    except DatabaseError as error:
        messages = {
            1062: "A record already uses one of those values.",
            1205: "Another change is in progress. Try again.",
            1213: "Another change was submitted at the same time. Try again.",
            1451: "This record is linked to other records and cannot be removed.",
            1452: "A selected record is no longer available.",
            1644: "The database rejected the change under an integrity rule. Review the record and try again.",
            3819: "A value failed validation. Review the form and try again.",
        }
        code = error.args[0] if error.args else None
        if code not in messages:
            raise
        flash(messages[code], "danger")
    else:
        flash(message(value) if callable(message) else message, "success")
    return redirect(url_for(endpoint, **route_values), code=303)


def text(name, label, max_length, *, required=True, default=None):
    value = request.form.get(name, "").strip()
    if not value:
        if required:
            raise Rejected(f"Enter {label}.")
        return default
    if len(value) > max_length:
        raise Rejected(f"Keep {label} within {max_length} characters.")
    return value


def select(name, label, allowed):
    value = request.form.get(name, "")
    if value not in allowed:
        raise Rejected(f"Choose a valid {label}.")
    return value


def identifier(name, label, *, required=True):
    value = request.form.get(name, "").strip()
    if not value and not required:
        return None
    if not value.isascii() or not value.isdecimal() or len(value) > 10:
        raise Rejected(f"Choose a valid {label}.")
    result = int(value)
    if not 0 < result <= 2147483647:
        raise Rejected(f"Choose a valid {label}.")
    return result


def decimal_number(name, label, minimum, maximum, scale, *, required=True):
    value = request.form.get(name, "").strip()
    if not value and not required:
        return None
    try:
        result = Decimal(value)
        if (len(value) > 24 or not result.is_finite() or not Decimal(minimum) <= result <= Decimal(maximum)
                or result != result.quantize(Decimal(1).scaleb(-scale))):
            raise InvalidOperation
    except InvalidOperation:
        raise Rejected(f"Enter {label} between {minimum} and {maximum} with up to {scale} decimal places.") from None
    return result


def calendar_date(name, label):
    value = request.form.get(name, "")
    try:
        result = date.fromisoformat(value)
        if result.year < 1000 or result.isoformat() != value:
            raise ValueError
    except ValueError:
        raise Rejected(f"Enter a valid {label}.") from None
    return result


def local_datetime(name, label):
    value = request.form.get(name, "")
    try:
        result = datetime.fromisoformat(value)
        if result.year < 1000 or (result.isoformat(timespec="minutes") != value
                                  and result.isoformat(timespec="seconds") != value):
            raise ValueError
    except ValueError:
        raise Rejected(f"Enter a valid {label}.") from None
    return result


def page(endpoint, sql, args=(), *, searchable=(), filters=(), sort=None, route_values=None):
    """Static column lists and sort expressions come from the calling module."""
    where = []
    params = list(args)
    route_values = route_values or {}
    querystring = dict(route_values)
    controls = []
    search = request.args.get("q", "").strip()[:100]
    if searchable:
        controls.append(field("q", "Search", value=search, required=False, maxlength=100))
        if search:
            lookup = search.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            clauses = [f"{column} LIKE %s ESCAPE '!'" for column in searchable]
            where.append("(" + " OR ".join(clauses) + ")")
            params.extend([f"%{lookup}%"] * len(searchable))
            querystring["q"] = search
    for name, label, choices in filters:
        requested = request.args.get(name, "")
        selected = next((value for value, _ in choices if str(value) == requested), None)
        controls.append(field(name, label, "select", selected, required=False, empty_label="All", options=choices))
        if selected is not None:
            where.append(f"{name} = %s")
            params.append(selected)
            querystring[name] = requested
    sort = sort or {"id": ("ID", "id DESC")}
    chosen = request.args.get("sort", "")
    if chosen not in sort:
        chosen = next(iter(sort))
    if len(sort) > 1:
        controls.append(field("sort", "Sort by", "select", chosen,
                              options=[(key, label) for key, (label, _) in sort.items()]))
        querystring["sort"] = chosen

    where_sql = " WHERE " + " AND ".join(where) if where else ""
    source = f" FROM ({sql}) AS listed_records{where_sql}"
    total = one("SELECT COUNT(*) AS total" + source, params)["total"]
    pages = max(1, ceil(total / PAGE_SIZE))
    requested_page = request.args.get("page", 1, type=int)
    page_number = max(1, min(pages, requested_page))
    ordering = sort[chosen][1]
    rows = query(f"SELECT *{source} ORDER BY {ordering} LIMIT %s OFFSET %s",
                 (*params, PAGE_SIZE, (page_number - 1) * PAGE_SIZE))
    prev_url = url_for(endpoint, page=page_number - 1, **querystring) if page_number > 1 else None
    next_url = url_for(endpoint, page=page_number + 1, **querystring) if page_number < pages else None
    return dict(rows=rows, filters=controls, page_url=url_for(endpoint, **route_values),
                pagination=dict(page=page_number, pages=pages, total=total,
                                prev_url=prev_url, next_url=next_url))


def records(**context):
    if current_app.config["APP_READ_ONLY"]:
        context["form_action"] = None
        for row in context["rows"]:
            row["_actions"] = [
                action for action in row.get("_actions", [])
                if action["method"] == "get" and not action["href"].endswith("/edit")
            ]
    return render_template("records.html", **context)
