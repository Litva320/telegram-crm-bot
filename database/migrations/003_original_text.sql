-- Добавляем колонку original_text для хранения свободного ввода оператора
ALTER TABLE subscribers ADD COLUMN IF NOT EXISTS original_text TEXT;