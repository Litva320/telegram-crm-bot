-- Добавляем request_number для хранения номера заявки при успешном закрытии
ALTER TABLE subscribers ADD COLUMN IF NOT EXISTS request_number TEXT;