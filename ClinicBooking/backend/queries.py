"""SQL snippets shared by several routes."""

# Extra columns for any query on `appointments a`:
#   services_list  -> "ECG, Echocardiogram"      services_count -> 2      total -> final price
SERVICES_COLS = """
    (SELECT GROUP_CONCAT(x.name, ', ') FROM appointment_services x WHERE x.appointment_id = a.id) AS services_list,
    (SELECT COUNT(*) FROM appointment_services x WHERE x.appointment_id = a.id) AS services_count,
    a.total_price AS total"""


def appointment_services(db, appointment_id):
    return db.execute("SELECT name, price FROM appointment_services WHERE appointment_id=? ORDER BY id",
                      (appointment_id,)).fetchall()
