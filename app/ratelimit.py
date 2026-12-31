"""Счётчики в памяти. Процесс один, поэтому Redis не нужен; после перезапуска счёт начинается заново."""
import time
from collections import deque


class Limiter:
    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.hits: dict[str, deque] = {}

    def _fresh(self, key: str) -> deque:
        now, q = time.monotonic(), self.hits.get(key)
        if q is None:
            return deque()
        while q and now - q[0] > self.seconds:
            q.popleft()
        if not q:
            del self.hits[key]
        return q

    def blocked(self, key: str) -> bool:
        return len(self._fresh(key)) >= self.limit

    def hit(self, key: str) -> None:
        q = self._fresh(key)
        q.append(time.monotonic())
        self.hits[key] = q
        if len(self.hits) > 20_000:
            for k in list(self.hits):
                self._fresh(k)

    def undo(self, key: str) -> None:
        if q := self.hits.get(key):
            q.pop()

    def reset(self, key: str) -> None:
        self.hits.pop(key, None)


login_fails = Limiter(6, 15 * 60)        # неверный пароль входа, с одного адреса
misses = Limiter(60, 10 * 60)            # перебор адресов. С запасом: за одним адресом может сидеть целый класс
unlock_ip = Limiter(8, 15 * 60)          # неверный пароль ссылки, с одного адреса
unlock_code = Limiter(40, 60 * 60)       # неверный пароль одной ссылки со всех адресов
guest_links = Limiter(30, 60 * 60)       # новые ссылки гостя, с одного адреса
guest_links_day = Limiter(100, 24 * 60 * 60)   # и за сутки, чтобы один человек не выбрал общий запас
guest_links_all = Limiter(1000, 24 * 60 * 60)  # то же от всех гостей: чтобы робот не занял все короткие адреса
strikes = Limiter(5, 60 * 60)            # подозрительные ссылки: после пятой гость час не создаёт ничего
wishes = Limiter(100, 60)            # желания под куранты: за одним адресом мобильной сети в полночь сидят многие, память бережёт wish.py
guest_files = Limiter(60, 10 * 60)       # обработка файлов, с одного адреса
