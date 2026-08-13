import fs from 'fs';
import { DatabaseSync } from 'node:sqlite';
import path from 'path';

/**
 * One SQLite file, written by the Python worker and read by these routes.
 *
 * The worker owns every write. Next only ever reads, which is why nothing here
 * creates a schema for the agent's own tables — a table conjured by a dashboard
 * refresh would hide the real problem, which is that the agent never ran.
 */
export function getDbPath(): string {
  const envPath = process.env.RAKSHAK_DB_PATH;
  if (envPath && fs.existsSync(envPath)) {
    return envPath;
  }
  const rootDbPath = path.resolve(process.cwd(), '..', 'backend', 'data', 'rakshak.db');
  if (fs.existsSync(rootDbPath)) {
    return rootDbPath;
  }
  return path.resolve(process.cwd(), 'data', 'rakshak.db');
}

/**
 * Open the database, hand it to `read`, and close it again.
 *
 * The dashboards poll every few seconds. Without the close, every poll leaks a
 * file handle and Windows eventually refuses to open another one.
 */
export function withDb<T>(read: (db: DatabaseSync) => T): T {
  const dbPath = getDbPath();
  const dbDir = path.dirname(dbPath);
  if (!fs.existsSync(dbDir)) {
    fs.mkdirSync(dbDir, { recursive: true });
  }

  const db = new DatabaseSync(dbPath);
  try {
    return read(db);
  } finally {
    db.close();
  }
}
