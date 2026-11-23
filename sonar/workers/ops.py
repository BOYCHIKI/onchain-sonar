"""Worker keandalan: backup harian dan pemantauan kesehatan."""
from .. import ops
from .base import Worker


class BackupWorker(Worker):
    name_id = "backup"

    def interval(self):
        return 900

    def tick(self):
        if ops.backup_due(self.app):
            ops.run_backup(self.app)


class HealthWorker(Worker):
    name_id = "health"

    def interval(self):
        return 60

    def tick(self):
        ops.heartbeat(self.app)
        ops.check_workers(self.app)
