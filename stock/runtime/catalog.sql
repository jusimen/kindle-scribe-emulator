-- Only the isolated profile disk uses this catalog. KFX can write nbk and
-- then report a sync/storage failure. Hold a provisional row for one
-- rollback so the supervisor can check the actual file when KFX exits.
.timeout 5000
CREATE TABLE IF NOT EXISTS OfflineCreates(uuid TEXT PRIMARY KEY);
CREATE TRIGGER IF NOT EXISTS OfflineCreateRollback BEFORE DELETE ON Nodes
WHEN OLD.node_type = 'STANDALONE_NOTEBOOK'
 AND OLD.creation_time >= CAST(strftime('%s','now') AS INTEGER) - 120
 AND json_extract(OLD.additional_data, '$.notebook_incomplete') = 1
 AND json_extract(OLD.additional_data, '$.sync_status') = 'PENDING_CREATION'
 AND json_extract(OLD.additional_data, '$.delete_state') = 0
 AND NOT EXISTS (SELECT 1 FROM OfflineCreates WHERE uuid = OLD.uuid)
BEGIN
    INSERT INTO OfflineCreates VALUES(OLD.uuid);
    SELECT RAISE(IGNORE);
END;
