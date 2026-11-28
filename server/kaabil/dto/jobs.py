from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.jobs import ConfirmedJob, JobDraft, JobStatus


class EmployerJobOut(Model):
    id: ObjectIdStr
    status: JobStatus
    details: JobDraft
    transcript: str
    note: str
    interested_count: int


class StudentJobOut(Model):
    id: ObjectIdStr
    details: ConfirmedJob
    interested: bool
