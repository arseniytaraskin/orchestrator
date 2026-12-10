from request_validator.admin import add_artifact, add_problem_class

add_artifact(
    "Номер телефона",
    r"(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}",
)
add_artifact("Лицевой счёт", r"\b\d{20}\b")
add_artifact("Адрес электронной почты", r"[\w.+-]+@[\w-]+\.[\w.-]+")

add_problem_class(
    "Проблема с личным счётом",
    ["Номер телефона", "Лицевой счёт"],
    description="Обращения по лицевому счёту",
)

add_problem_class(
    "Проблема с доступом",
    ["Номер телефона", "Адрес электронной почты"],
    description="Проблемы со входом в систему",
)