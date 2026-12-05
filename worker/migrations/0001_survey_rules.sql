-- For a D1 database created before per-survey rules. New databases get the column from schema.sql.
--   npx wrangler d1 execute private-delphi --remote --file=migrations/0001_survey_rules.sql
ALTER TABLE surveys ADD COLUMN rules TEXT;
