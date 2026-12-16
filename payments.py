from flask import Blueprint, g, url_for

from auth import require_roles
from db import call
from ops import (Rejected, action, field, locked_row, mutate, options, page, records, select)
from vehicles import is_customer


payments_bp = Blueprint("payments", __name__)
ROLES = ("admin", "employee", "customer")
METHODS = ("card", "app", "invoice")
ENDPOINT = "payments.list_payments"


def lock_session(cursor, session_id):
    sql = "SELECT * FROM sessions WHERE session_id = %s"
    args = (session_id,)
    if is_customer():
        sql += " AND user_id = %s"
        args += (g.user["user_id"],)
    return locked_row(cursor, sql + " FOR UPDATE", args)


def payment_action(href):
    return action(href, "Record payment", "post",
                  fields=[field("method", "Payment method", "select", options=options(METHODS))],
                  confirm="Record this demonstration payment?")


def submit_payment(session_id, redirect_endpoint):
    def apply(cursor):
        method = select("method", "payment method", METHODS)
        session = lock_session(cursor, session_id)
        payment = locked_row(cursor, "SELECT amount, status FROM payments WHERE session_id = %s FOR UPDATE",
                             (session_id,))
        if payment["status"] == "paid":
            raise Rejected("This payment has already been recorded.")
        if session["cost"] is None or session["cost"] < 0 or payment["amount"] != session["cost"]:
            raise Rejected("The payment amount does not match the recorded session cost.")
        call(cursor, "sp_pay_session", (session_id, method))

    return mutate(redirect_endpoint, apply, "Payment recorded.")


@payments_bp.get("/payments")
@require_roles(*ROLES)
def list_payments():
    sql = """SELECT p.payment_id, p.session_id, p.amount, p.method, p.status, p.paid_at,
                    u.name AS customer, d.garage, s.start_time
             FROM payments p JOIN sessions s ON s.session_id = p.session_id
             JOIN users u ON u.user_id = s.user_id
             JOIN v_session_details d ON d.session_id = s.session_id"""
    args = ()
    customer_view = is_customer()
    if customer_view:
        sql += " WHERE s.user_id = %s"
        args = (g.user["user_id"],)
    state = page(
        ENDPOINT, sql, args, searchable=("session_id", "garage") if customer_view else ("session_id", "garage", "customer"),
        filters=(("status", "Status", options(("pending", "paid", "failed"))), ("method", "Method", options(METHODS))),
        sort={"new": ("Newest session", "start_time DESC, session_id DESC"),
              "amount": ("Highest amount", "amount DESC, session_id DESC"),
              "paid": ("Most recently paid", "paid_at DESC, session_id DESC")},
    )
    for row in state["rows"]:
        key = dict(session_id=row["session_id"])
        row["_actions"] = [action(url_for("sessions.session_detail", **key), "Session")]
        if row["status"] != "paid":
            row["_actions"].append(payment_action(url_for("payments.record_payment", **key)))
    columns = [("session_id", "Session"), ("garage", "Garage"), ("amount", "Amount"), ("method", "Method"),
               ("status", "Status"), ("paid_at", "Paid at")]
    if not customer_view:
        columns.insert(1, ("customer", "Customer"))
    return records(**state, title="Payments", description="Review balances and record demonstration payments.",
                   columns=columns)


@payments_bp.post("/payments/<int:session_id>/record")
@require_roles(*ROLES)
def record_payment(session_id):
    return submit_payment(session_id, ENDPOINT)
