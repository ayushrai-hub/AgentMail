# Backup and recovery

The lab database is PostgreSQL `agentmail_lab`. Backups use `pg_dump` custom format. Dump files stay in `.run/backups/` and are not committed.

## Backup

```bash
chmod +x scripts/backup.sh scripts/restore.sh
scripts/backup.sh
```

Equivalent manual command:

```bash
pg_dump --format=custom --file=.run/backups/agentmail_lab.dump agentmail_lab
```

## Restore into a scratch database

Never restore over the live lab database unless you intend to replace it.

```bash
scripts/restore.sh .run/backups/agentmail_lab.dump agentmail_lab_restore
```

Verify the restored copy:

```bash
psql -d agentmail_lab_restore -c "select count(*) from experiments;"
psql -d agentmail_lab_restore -c "select version_num from alembic_version;"
```

## Rollback a migration

Alembic head is `8c4e1a92d6b1`. Downgrade is tested against a scratch database, not the live lab:

```bash
createdb agentmail_lab_migrate_test
DATABASE_URL=postgresql+psycopg://localhost:5432/agentmail_lab_migrate_test alembic upgrade head
DATABASE_URL=postgresql+psycopg://localhost:5432/agentmail_lab_migrate_test alembic downgrade base
DATABASE_URL=postgresql+psycopg://localhost:5432/agentmail_lab_migrate_test alembic upgrade head
dropdb agentmail_lab_migrate_test
```

## Recovery after a failed experiment

Failed experiments, traces, evaluations, and audit logs are retained. Restart the API and worker after restoring environment variables. The API backfills missing execution traces on startup.
