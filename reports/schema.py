from ninja import Schema


class MessageSchema(Schema):
    message: str


class HoursRowSchema(Schema):
    worker_name: str
    employee_id: str
    visits: int
    total_hours: float