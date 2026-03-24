-- Añade ID oficial de la NBA (usado en /stats/team/{id})
-- Ejecutar una vez si ya aplicaste schema.sql sin esta columna:
--   docker exec -i nba-mysql mysql -u nba_user -pPASSWORD nba_predictions < v1/src/db/migrations/001_add_nba_team_id.sql

USE nba_predictions;

ALTER TABLE teams
  ADD COLUMN nba_team_id BIGINT NULL UNIQUE COMMENT 'NBA API / stats URL team id' AFTER id;
