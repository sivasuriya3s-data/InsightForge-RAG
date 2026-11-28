-- Runs once on first start. POSTGRES_DB (insightforge) is created by the image.
-- Langfuse gets its own database in a separate container (langfuse-postgres).
SELECT 1;
