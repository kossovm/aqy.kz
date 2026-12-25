"""Описание PDF-инструментов: по нему строятся и меню, и страница каждого инструмента."""

PDF = ".pdf,application/pdf"
IMG = ".jpg,.jpeg,.png,.webp,.heic,.heif,.bmp,.gif,.tif,.tiff"
OFFICE = ".docx,.doc,.odt,.rtf,.txt,.xlsx,.xls,.ods,.csv,.pptx,.ppt,.odp"
LANGS = {"type": "select", "key": "langs", "label": "Языки в документе", "options": [
    ["rus+kaz+eng", "Русский, казахский, английский"], ["rus+eng", "Русский и английский"],
    ["kaz+rus", "Казахский и русский"], ["eng", "Только английский"]]}

PDF_TOOLS = {
    "merge": {
        "op": "merge", "title": "Сшить PDF", "hint": "Несколько файлов в один, в нужном порядке",
        "accept": PDF, "many": True, "min": 2, "action": "Сшить", "fields": []},
    "split": {
        "op": "split", "title": "Разделить PDF", "hint": "По диапазонам, по одной странице или вытащить нужные",
        "accept": PDF, "action": "Разделить", "fields": [
            {"type": "radio", "key": "mode", "label": "Как делить", "options": [
                ["ranges", "Каждый диапазон отдельным файлом"], ["extract", "Выбранные страницы одним файлом"],
                ["every", "Через каждые несколько страниц"], ["each", "Каждую страницу отдельно"]]},
            {"type": "text", "key": "ranges", "label": "Страницы", "placeholder": "1-3, 5, 8-", "show": {"mode": ["ranges", "extract"]}},
            {"type": "number", "key": "every", "label": "По сколько страниц", "value": 2, "min": 1, "max": 1000, "show": {"mode": ["every"]}}]},
    "pages": {
        "op": "pages", "title": "Страницы", "hint": "Переставить, повернуть, удалить",
        "accept": PDF, "action": "Собрать PDF", "special": "pages", "fields": []},
    "word": {
        "op": "word", "title": "PDF в Word", "hint": "Документ .docx, скан сначала распознается",
        "accept": PDF, "action": "Перевести в Word", "fields": [LANGS | {"label": "Языки, если это скан"}]},
    "office": {
        "op": "office", "title": "Word, Excel, PowerPoint в PDF", "hint": "Несколько файлов сошьются в один",
        "accept": OFFICE, "many": True, "action": "Перевести в PDF", "fields": []},
    "topdf": {
        "op": "topdf", "title": "Картинки в PDF", "hint": "JPG, PNG, WebP и HEIC с айфона",
        "accept": IMG + "," + PDF, "many": True, "action": "Собрать PDF", "fields": [
            {"type": "radio", "key": "size", "label": "Страница", "options": [["a4", "Лист A4"], ["fit", "По размеру картинки"]]},
            {"type": "radio", "key": "margin", "label": "Поля", "options": [["small", "Небольшие"], ["none", "Без полей"], ["big", "Широкие"]]}]},
    "images": {
        "op": "images", "title": "PDF в картинки", "hint": "Каждая страница в JPG или PNG",
        "accept": PDF, "action": "Сделать картинки", "fields": [
            {"type": "radio", "key": "format", "label": "Формат", "options": [["jpg", "JPG, легче"], ["png", "PNG, без потерь"]]},
            {"type": "radio", "key": "dpi", "label": "Качество", "number": True, "value": 150,
             "options": [[100, "Для экрана"], [150, "Обычное"], [300, "Для печати"]]}]},
    "text": {
        "op": "text", "title": "PDF в текст", "hint": "Чистый .txt, скан распознается",
        "accept": PDF, "action": "Достать текст", "fields": [LANGS | {"label": "Языки, если это скан"}]},
    "ocr": {
        "op": "ocr", "title": "Распознать скан", "hint": "Вид тот же, но текст ищется и копируется",
        "accept": PDF, "action": "Распознать", "fields": [LANGS]},
    "compress": {
        "op": "compress", "title": "Сжать PDF", "hint": "Уменьшить вес за счёт картинок",
        "accept": PDF, "action": "Сжать", "fields": [
            {"type": "radio", "key": "level", "label": "Насколько сильно", "value": "medium", "options": [
                ["light", "Слегка, для печати"], ["medium", "Средне, для почты"], ["strong", "Сильно, лишь бы пролезло"]]}]},
    "numbers": {
        "op": "numbers", "title": "Номера страниц", "hint": "С любого числа, титул можно пропустить",
        "accept": PDF, "action": "Пронумеровать", "fields": [
            {"type": "radio", "key": "place", "label": "Где внизу", "options": [["center", "По центру"], ["right", "Справа"], ["left", "Слева"]]},
            {"type": "number", "key": "start", "label": "Начать с числа", "value": 1, "min": 0, "max": 99999},
            {"type": "number", "key": "skip", "label": "Пропустить страниц в начале", "value": 0, "min": 0, "max": 1000},
            {"type": "check", "key": "total", "label": "Писать «3 / 12»"}]},
    "watermark": {
        "op": "watermark", "title": "Водяной знак", "hint": "Полупрозрачная надпись по диагонали",
        "accept": PDF, "action": "Поставить знак", "fields": [
            {"type": "text", "key": "text", "label": "Надпись", "placeholder": "Черновик", "required": True},
            {"type": "range", "key": "opacity", "label": "Заметность", "value": 18, "min": 5, "max": 60}]},
    "protect": {
        "op": "protect", "title": "Поставить пароль", "hint": "Шифрование AES-256",
        "accept": PDF, "action": "Закрыть паролем", "fields": [
            {"type": "password", "key": "password", "label": "Пароль", "required": True}]},
    "unlock": {
        "op": "unlock", "title": "Снять пароль", "hint": "Если ты его знаешь",
        "accept": PDF, "action": "Снять пароль", "fields": [
            {"type": "password", "key": "password", "label": "Пароль от файла"}]},
}

PDF_ORDER = ["merge", "split", "pages", "word", "office", "topdf", "images", "compress", "ocr", "text",
             "numbers", "watermark", "protect", "unlock"]
