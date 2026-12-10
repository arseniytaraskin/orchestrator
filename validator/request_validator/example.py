from .core import validate_request

problem_class = "Проблема с личным счётом"
text = "Не могу войти в кабинет. Телефон: +7 999 123-45-67"

result = validate_request(problem_class, text)

if result is True:
    print("Обращение можно принимать")
else:
    _, missing = result
    print(f"В обращении не хватает: {', '.join(missing)}")