"""Портфолио и страницы получателя ссылки на трёх языках. Остальные тексты сайта переведены в i18n.py."""

LINKS = {
    "email": "kossovm@outlook.com",
    "github": "https://github.com/kossovm",
    "linkedin": "https://linkedin.com/in/kossovm",
    "whatsapp": "https://wa.me/kossovm",
    "telegram": "https://t.me/kossovm",
    "instagram": "https://instagram.com/kossovm",
    "report": "https://drive.google.com/file/d/1dAKIu0cBJoaM5M8uIntddyK7cyBX5Z4t/view",
    "pitch": "https://www.youtube.com/live/uZsEcgugEkk?si=HRDfIjXyWDRBzsy4&t=9840",
    "disaster": "https://b2a.kz/dispres",
    "aqylab": "https://b2a.kz/aqypres",
}

# Подвал всех страниц: один ник во всех соцсетях.
HANDLE = "@kossovm"
SOCIAL = [(name, LINKS[name.lower()]) for name in ("GitHub", "WhatsApp", "Telegram", "Instagram", "LinkedIn")]

# Живые проекты одним рядом: адрес и картинка из static/img/works. Названия и подписи лежат в каждом языке под теми же именами.
SITES = {
    "github": (LINKS["github"], "github.svg"),
    "qb": ("https://qb.aqy.kz", "qb.svg"),
    "dorm": ("https://dorm.kz", "dorm.svg"),
    "room": ("https://dorm.kz/404", "room404.webp"),
    "tezjol": ("https://aqy.kz/tezjol", "tezjol.svg"),
}

EN = {
    "name": "Maksim Kossov",
    "title": "Maksim Kossov: hardware, machine learning, web",
    "lead": "Computer Science student at Satbayev University × City University of Hong Kong. Founder of AqyPOS, the .project tech incubator and the technology lab at Aqbobek Technopark.",
    "ui": {
        "work": "Projects", "awards": "Awards", "skills": "Skills", "education": "Education", "skip": "Skip to content",
        "here": "/portfolio",
        "board": "Colour", "terminal": "Terminal", "close": "Close", "command": "Command", "place": "Aktobe, Kazakhstan", "sites": "Live projects",
    },
    "sites": {
        "github": ["GitHub", "The code of this site and my other projects"],
        "qb": ["Question Bank", "SAT and NUET question bank for Turan school"],
        "dorm": ["dorm.kz", "Management system for student houses with an AI agent on WhatsApp"],
        "room": ["Room 404", "My room in a student house. An Almaty screensaver with a music player and easter eggs"],
        "tezjol": ["Tezjol", "First-semester web programming project. Every line of every file has been read!"],
    },
    "work": [
        {
            "id": "technopark", "name": "Aqbobek Technopark", "when": "Sep 2025 – Present",
            "role": "Founder of the technology lab, Engineering Instructor",
            "points": [
                "Directed a $20k budget via logistics arbitrage to acquire $55k in hardware (CNC, 3D-farms), saving $35k. Designed CAD layouts and commissioned 4 engineering zones.",
                "Manage daily lab operations (30 hrs/wk) and a custom hardware curriculum, facilitating R&D sprints for 150+ students weekly. Organized events from school to national level.",
            ],
            "tech": "", "link": ["Infrastructure report", LINKS["report"]],
        },
        {
            "id": "aqypos", "name": "AqyPOS", "when": "Oct 2025 – Aug 2026",
            "role": "Founder, Full-Stack Engineer",
            "points": [
                "Finalist, nFactorial Incubator 2026. $700 revenue in 2 months from paying coffee-shop clients.",
                "Shipped a multi-tenant POS to production: FIFO inventory with weighted-average costing, double-entry accounting (230 tests), waiter and kitchen modes.",
                "Integrated iiko Cloud API and PAX A930RTX terminals by reverse-engineering the undocumented protocol.",
            ],
            "tech": "FastAPI, PostgreSQL, Redis, Next.js, Docker, iiko Cloud API, PAX SDK", "link": ["Watch the pitch", LINKS["pitch"]],
        },
        {
            "id": "disastervision", "name": "DisasterVision", "when": "May 2024 – May 2025",
            "role": "Web Developer, Data Scientist, Hardware Engineer",
            "points": [
                "Built a multi-model ML stack (91–92% accuracy, TensorFlow/Keras): GRU for flood time-series forecasting, CNN autoencoders for satellite wildfire detection, GANs for flood-spread simulation.",
                "Built energy-harvesting IoT nodes for hydrological data. Endorsed by KazHydromet and integrated into the national disaster-forecasting framework with the Ionosphere Institute.",
            ],
            "tech": "Python (TensorFlow, Keras, GANs), Google Earth Engine, React Native, C/C++ (IoT)", "link": ["Presentation", LINKS["disaster"]],
        },
        {
            "id": "aqylab", "name": "AqyLab", "when": "Oct 2023 – Mar 2026",
            "role": "CEO, AI Engineer, Hardware Engineer, Full-Stack Developer",
            "points": [
                "Built an IoT lab station with a custom ESP32-S3 board, 18 sensors and 3D-printed enclosures. Beta-tested across 7 schools. Secured a $1,000 founder grant from Terricon Valley for rapid prototyping.",
            ],
            "tech": "ESP32-S3 (C/C++), PCB design (EasyEDA, JLCPCB), 3D modeling and printing, IoT integration", "link": ["Presentation", LINKS["aqylab"]],
        },
    ],
    "lead_title": "Leadership",
    "leadership": [
        {"name": ".project", "role": "Founder of the tech incubator",
         "text": "Mentored 200+ students and validated 100+ project ideas, resulting in 30+ teams winning national awards. 1st place ($8,000) at Samsung Solve for Tomorrow 2026."},
        {"name": "HackNIS? and AIS", "role": "Lead organizer",
         "text": "The regional “HackNIS?” tech hackathon and the National AIS Hackathon, with a total prize pool of $4,000."},
    ],
    "awards": [
        ["Mar 2026", "Silver", "INFOMATRIX ASIA, international", "AqyLab"],
        ["Apr 2025", "1st place", "Kazrockets Satellite Design Tournament", ""],
        ["Mar 2025", "Gold", "INFOMATRIX ASIA, international", "DisasterVision"],
        ["Feb 2025", "1st place", "National Science Project Olympiad, Kazakhstan", "DisasterVision"],
        ["Nov 2024", "1st place", "NURIS Hardware Challenge 4.0", "DisasterVision"],
        ["Apr 2024", "2nd place", "Kazrockets Satellite Design Tournament", ""],
        ["Mar 2024", "1st place", "NURIS Hardware Challenge 3.0", "AqyLab"],
    ],
    "education": [
        {"name": "Satbayev University × City University of Hong Kong", "text": "BSc Computer Science (2+2), Almaty → Hong Kong", "when": "Sep 2026 – June 2030"},
        {"name": "Nazarbayev Intellectual School of Physics and Mathematics", "text": "Aktobe, Kazakhstan. SAT Math 800", "when": "Graduated June 2026"},
    ],
    "skills": [
        ["Programming & AI", "Python (TensorFlow, Keras, GANs), Arduino and ESP32 (C/C++), data science, computer vision, machine learning"],
        ["Web & apps", "React Native, HTML/CSS, JavaScript, Django, Telegram Mini Apps and bots, Android Studio (Java)"],
        ["Hardware & IoT", "Circuit design, PCB prototyping, 3D printing, 3D modeling"],
        ["People", "Project management, public speaking, grant writing, team leadership"],
    ],
    "languages": ["Languages", "Russian (native), Kazakh (fluent), English (advanced)"],
}

RU = {
    "name": "Максим Косов",
    "title": "Максим Косов: железо, машинное обучение, веб",
    "lead": "Студент Computer Science в Satbayev University × City University of Hong Kong. Основатель AqyPOS, техноинкубатора .project и технологической лаборатории Aqbobek Technopark.",
    "ui": {
        "work": "Проекты", "awards": "Награды", "skills": "Навыки", "education": "Образование", "skip": "К содержанию",
        "here": "/portfolio/ru",
        "board": "Цвет", "terminal": "Терминал", "close": "Закрыть", "command": "Команда", "place": "Актобе, Казахстан", "sites": "Живые проекты",
    },
    "sites": {
        "github": ["GitHub", "Код этого сайта и других моих проектов"],
        "qb": ["Question Bank", "Банк вопросов SAT и NUET для школы Turan"],
        "dorm": ["dorm.kz", "Система менеджмента студенческих домов с ИИ-агентом на базе WhatsApp"],
        "room": ["Комната 404", "Моя комната в студенческом доме. Алматинская заставка с плеером и пасхалками"],
        "tezjol": ["Tezjol", "Проект 1 семестра по веб-программированию. Прочитана каждая строчка каждого файла!"],
    },
    "work": [
        {
            "id": "technopark", "name": "Aqbobek Technopark", "when": "сентябрь 2025 – сейчас",
            "role": "Основатель технологической лаборатории, инженер-преподаватель",
            "points": [
                "Распорядился бюджетом $20\u00a0тыс. так, что за счёт логистики купил оборудования на $55\u00a0тыс. (ЧПУ, 3D-фермы) и сэкономил $35\u00a0тыс. Спроектировал планировку в CAD и запустил 4 инженерные зоны.",
                "Веду ежедневную работу лаборатории (30 часов в неделю) и собственную программу по железу: R&D-спринты для 150+ учеников каждую неделю. Проводил мероприятия от школьных до национальных.",
            ],
            "tech": "", "link": ["Отчёт об инфраструктуре", LINKS["report"]],
        },
        {
            "id": "aqypos", "name": "AqyPOS", "when": "октябрь 2025 – август 2026",
            "role": "Основатель, фулстек-разработчик",
            "points": [
                "Финалист nFactorial Incubator 2026. $700 выручки за 2 месяца от кофеен, которые платят за продукт.",
                "Выпустил в продакшн мультитенантную кассу: склад по FIFO со средневзвешенной себестоимостью, двойная бухгалтерская запись (230 тестов), режимы официанта и кухни.",
                "Подключил iiko Cloud API и терминалы PAX A930RTX, разобрав недокументированный протокол.",
            ],
            "tech": "FastAPI, PostgreSQL, Redis, Next.js, Docker, iiko Cloud API, PAX SDK", "link": ["Смотреть питч", LINKS["pitch"]],
        },
        {
            "id": "disastervision", "name": "DisasterVision", "when": "май 2024 – май 2025",
            "role": "Веб-разработчик, дата-сайентист, инженер-электронщик",
            "points": [
                "Собрал связку ML-моделей (точность 91–92%, TensorFlow/Keras): GRU прогнозирует паводки по временным рядам, свёрточные автоэнкодеры находят лесные пожары на снимках со спутника, GAN моделируют разлив воды.",
                "Сделал IoT-узлы со сбором энергии из среды для гидрологических данных. Проект одобрил Казгидромет, вместе с Институтом ионосферы его включили в национальную систему прогнозирования катастроф.",
            ],
            "tech": "Python (TensorFlow, Keras, GAN), Google Earth Engine, React Native, C/C++ (IoT)", "link": ["Презентация", LINKS["disaster"]],
        },
        {
            "id": "aqylab", "name": "AqyLab", "when": "октябрь 2023 – март 2026",
            "role": "CEO, ИИ-инженер, инженер-электронщик, фулстек-разработчик",
            "points": [
                "Собрал лабораторную IoT-станцию: своя плата на ESP32-S3, 18 датчиков, корпуса с 3D-принтера. Бета-тест прошёл в 7 школах. Terricon Valley дал основателю грант $1\u00a0000 на быстрые прототипы.",
            ],
            "tech": "ESP32-S3 (C/C++), платы в EasyEDA и JLCPCB, 3D-моделирование и печать, IoT", "link": ["Презентация", LINKS["aqylab"]],
        },
    ],
    "lead_title": "Лидерство",
    "leadership": [
        {"name": ".project", "role": "Основатель техноинкубатора",
         "text": "Помог 200+ ученикам как ментор, проверил 100+ идей проектов, 30+ команд взяли национальные награды. 1 место ($8\u00a0000) на Samsung Solve for Tomorrow 2026."},
        {"name": "HackNIS? и AIS", "role": "Главный организатор",
         "text": "Региональный хакатон «HackNIS?» и национальный хакатон AIS с общим призовым фондом $4\u00a0000."},
    ],
    "awards": [
        ["март 2026", "Серебро", "INFOMATRIX ASIA, международный", "AqyLab"],
        ["апрель 2025", "1 место", "Kazrockets, турнир по проектированию спутников", ""],
        ["март 2025", "Золото", "INFOMATRIX ASIA, международный", "DisasterVision"],
        ["февраль 2025", "1 место", "Национальная олимпиада научных проектов, Казахстан", "DisasterVision"],
        ["ноябрь 2024", "1 место", "NURIS Hardware Challenge 4.0", "DisasterVision"],
        ["апрель 2024", "2 место", "Kazrockets, турнир по проектированию спутников", ""],
        ["март 2024", "1 место", "NURIS Hardware Challenge 3.0", "AqyLab"],
    ],
    "education": [
        {"name": "Satbayev University × City University of Hong Kong", "text": "Бакалавриат Computer Science (2+2), Алматы → Гонконг", "when": "сентябрь 2026 – июнь 2030"},
        {"name": "Назарбаев Интеллектуальная школа физико-математического направления", "text": "Актобе, Казахстан. SAT Math 800", "when": "выпуск в июне 2026"},
    ],
    "skills": [
        ["Код и ИИ", "Python (TensorFlow, Keras, GAN), Arduino и ESP32 (C/C++), анализ данных, компьютерное зрение, машинное обучение"],
        ["Веб и приложения", "React Native, HTML/CSS, JavaScript, Django, Telegram Mini Apps и боты, Android Studio (Java)"],
        ["Железо и IoT", "Схемотехника, прототипы плат, 3D-печать, 3D-моделирование"],
        ["Люди", "Управление проектами, публичные выступления, заявки на гранты, руководство командой"],
    ],
    "languages": ["Языки", "русский (родной), казахский (свободно), английский (продвинутый)"],
}

KK = {
    "name": "Максим Косов",
    "title": "Максим Косов: электроника, машиналық оқыту, веб",
    "lead": "Satbayev University × City University of Hong Kong университеттерінің Computer Science студенті. AqyPOS-тың, .project техноинкубаторының және Aqbobek Technopark технологиялық зертханасының негізін қалаушы.",
    "ui": {
        "work": "Жобалар", "awards": "Марапаттар", "skills": "Дағдылар", "education": "Білімі", "skip": "Мазмұнға өту",
        "here": "/portfolio/kk",
        "board": "Түс", "terminal": "Терминал", "close": "Жабу", "command": "Команда", "place": "Ақтөбе, Қазақстан", "sites": "Жұмыс істеп тұрған жобалар",
    },
    "sites": {
        "github": ["GitHub", "Осы сайттың және басқа жобаларымның коды"],
        "qb": ["Question Bank", "Turan мектебіне арналған SAT және NUET сұрақтар банкі"],
        "dorm": ["dorm.kz", "Студенттік үйлерді басқару жүйесі, WhatsApp негізіндегі ЖИ-агенті бар"],
        "room": ["404-бөлме", "Студенттік үйдегі менің бөлмем. Плеері мен пасхалкалары бар алматылық экран сақтағыш"],
        "tezjol": ["Tezjol", "Веб-бағдарламалаудан 1-семестр жобасы. Әр файлдың әр жолы оқылды!"],
    },
    "work": [
        {
            "id": "technopark", "name": "Aqbobek Technopark", "when": "2025 қыркүйек – қазір",
            "role": "Технологиялық зертхананың негізін қалаушы, инженер-оқытушы",
            "points": [
                "$20\u00a0мыңдық бюджетті логистиканың есебінен тиімді жұмсап, $55\u00a0мыңдық жабдық (CNC, 3D-фермалар) сатып алдым, сөйтіп $35\u00a0мың үнемдедім. Зертхананың ішкі жоспарын CAD-та жобалап, 4 инженерлік аймақты іске қостым.",
                "Зертхананың күнделікті жұмысын (аптасына 30 сағат) және электроника бойынша өз бағдарламамды жүргіземін: апта сайын 150+ оқушыға арналған R&D-спринттер. Мектеп деңгейінен республикалық деңгейге дейінгі іс-шараларды ұйымдастырдым.",
            ],
            "tech": "", "link": ["Инфрақұрылым туралы есеп", LINKS["report"]],
        },
        {
            "id": "aqypos", "name": "AqyPOS", "when": "2025 қазан – 2026 тамыз",
            "role": "Негізін қалаушы, фулстек-әзірлеуші",
            "points": [
                "nFactorial Incubator 2026 финалисі. Өнімге ақы төлейтін кофеханалардан 2 айда $700 түсім түсті.",
                "Мультитенантты кассаны өндірістік ортаға шығардым: орташа өлшенген өзіндік құны бар FIFO қоймасы, екіжақты бухгалтерлік жазба (230 тест), даяшы және ас үй режимдері.",
                "Құжатталмаған протоколды талдап шығып, iiko Cloud API мен PAX A930RTX терминалдарын қостым.",
            ],
            "tech": "FastAPI, PostgreSQL, Redis, Next.js, Docker, iiko Cloud API, PAX SDK", "link": ["Питчті көру", LINKS["pitch"]],
        },
        {
            "id": "disastervision", "name": "DisasterVision", "when": "2024 мамыр – 2025 мамыр",
            "role": "Веб-әзірлеуші, дата-сайентист, инженер-электроншы",
            "points": [
                "Бірнеше ML-модельден тұратын жүйе құрдым (дәлдігі 91–92%, TensorFlow/Keras): GRU уақыттық қатарлар бойынша су тасқынын болжайды, конволюциялық автоэнкодерлер спутник суреттерінен орман өртін табады, GAN судың жайылуын модельдейді.",
                "Гидрологиялық деректерге арналған, қуатты қоршаған ортадан жинайтын IoT-тораптар жасадым. Жобаны Қазгидромет мақұлдады, Ионосфера институтымен бірге ол апаттарды болжаудың ұлттық жүйесіне енгізілді.",
            ],
            "tech": "Python (TensorFlow, Keras, GAN), Google Earth Engine, React Native, C/C++ (IoT)", "link": ["Таныстырылым", LINKS["disaster"]],
        },
        {
            "id": "aqylab", "name": "AqyLab", "when": "2023 қазан – 2026 наурыз",
            "role": "CEO, ЖИ-инженер, инженер-электроншы, фулстек-әзірлеуші",
            "points": [
                "Зертханалық IoT-станция құрастырдым: ESP32-S3 негізіндегі өз платам, 18 датчик, 3D-принтерде басылған корпустар. Бета-тест 7 мектепте өтті. Жобаның негізін қалаушы ретінде Terricon Valley-ден жылдам прототиптер жасауға $1\u00a0000 грант алдым.",
            ],
            "tech": "ESP32-S3 (C/C++), EasyEDA және JLCPCB платалары, 3D-модельдеу және басып шығару, IoT", "link": ["Таныстырылым", LINKS["aqylab"]],
        },
    ],
    "lead_title": "Көшбасшылық",
    "leadership": [
        {"name": ".project", "role": "Техноинкубатордың негізін қалаушы",
         "text": "200+ оқушыға тәлімгер болдым, 100+ жоба идеясын тексердім, 30+ команда республикалық марапат алды. Samsung Solve for Tomorrow 2026 байқауында 1-орын ($8\u00a0000)."},
        {"name": "HackNIS? және AIS", "role": "Бас ұйымдастырушы",
         "text": "Өңірлік «HackNIS?» хакатоны және республикалық AIS хакатоны, жалпы жүлде қоры $4\u00a0000."},
    ],
    "awards": [
        ["2026 наурыз", "Күміс", "INFOMATRIX ASIA, халықаралық", "AqyLab"],
        ["2025 сәуір", "1-орын", "Kazrockets, спутник жобалау турнирі", ""],
        ["2025 наурыз", "Алтын", "INFOMATRIX ASIA, халықаралық", "DisasterVision"],
        ["2025 ақпан", "1-орын", "Ғылыми жобалардың республикалық олимпиадасы, Қазақстан", "DisasterVision"],
        ["2024 қараша", "1-орын", "NURIS Hardware Challenge 4.0", "DisasterVision"],
        ["2024 сәуір", "2-орын", "Kazrockets, спутник жобалау турнирі", ""],
        ["2024 наурыз", "1-орын", "NURIS Hardware Challenge 3.0", "AqyLab"],
    ],
    "education": [
        {"name": "Satbayev University × City University of Hong Kong", "text": "Computer Science бакалавриаты (2+2), Алматы → Гонконг", "when": "2026 қыркүйек – 2030 маусым"},
        {"name": "Физика-математика бағытындағы Назарбаев Зияткерлік мектебі", "text": "Ақтөбе, Қазақстан. SAT Math 800", "when": "2026 жылғы маусымда бітірдім"},
    ],
    "skills": [
        ["Код және ЖИ", "Python (TensorFlow, Keras, GAN), Arduino және ESP32 (C/C++), деректерді талдау, компьютерлік көру, машиналық оқыту"],
        ["Веб және қосымшалар", "React Native, HTML/CSS, JavaScript, Django, Telegram Mini Apps және боттар, Android Studio (Java)"],
        ["Электроника және IoT", "Схемотехника, плата прототиптері, 3D-басып шығару, 3D-модельдеу"],
        ["Адамдар", "Жобаларды басқару, көпшілік алдында сөйлеу, грантқа өтінім жазу, команданы басқару"],
    ],
    "languages": ["Тілдер", "орыс (ана тілі), қазақ (еркін), ағылшын (жоғары деңгей)"],
}

PORTFOLIO = {"en": EN, "ru": RU, "kk": KK}

# Страницы, которые видит получатель короткой ссылки.
PUBLIC = {
    "en": {
        "gone_title": "Nothing here", "gone": "This address is empty. The link may have expired or been opened already.",
        "slow_title": "Too many attempts", "slow": "Wait about fifteen minutes and try again.",
        "broken_title": "Something broke", "broken": "Try again in a minute.",
        "skip": "Skip to content", "home": "Go to {host}", "copy_text": "Copy text", "copied": "Copied", "raw": "Open as plain text", "select": "Text selected, copy it",
        "ask_title": "Password needed", "ask": "The sender protected this link.", "password": "Password", "open": "Open",
        "wrong": "Wrong password.",
        "once_title": "Opens only once", "once": "After you press the button the content is erased from the server for good.", "show": "Show it",
        "once_note": "This was a one-time link. The text is already erased from the server, so copy it now if you need it.",
        "leave_title": "This link goes to", "leave": "Continue", "wrap": "Wrap lines",
    },
    "ru": {
        "gone_title": "Здесь пусто", "gone": "По этому адресу ничего нет. Возможно, срок ссылки вышел или её уже открыли.",
        "slow_title": "Слишком много попыток", "slow": "Подожди минут пятнадцать и попробуй снова.",
        "broken_title": "Что-то сломалось", "broken": "Попробуй ещё раз через минуту.",
        "skip": "К содержанию", "home": "На {host}", "copy_text": "Скопировать текст", "copied": "Скопировано", "raw": "Открыть без оформления", "select": "Текст выделен, скопируй его",
        "ask_title": "Нужен пароль", "ask": "Отправитель закрыл эту ссылку паролем.", "password": "Пароль", "open": "Открыть",
        "wrong": "Пароль не подошёл.",
        "once_title": "Откроется один раз", "once": "После нажатия содержимое навсегда сотрётся с сервера.", "show": "Показать",
        "once_note": "Это была одноразовая ссылка. Текст уже стёрт с сервера: если он нужен, скопируй сейчас.",
        "leave_title": "Ссылка ведёт на", "leave": "Перейти", "wrap": "Переносить строки",
    },
    "kk": {
        "gone_title": "Мұнда ештеңе жоқ", "gone": "Бұл мекенжай бос. Сілтеменің мерзімі өткен не оны біреу ашып қойған болуы мүмкін.",
        "slow_title": "Әрекет тым көп болды", "slow": "Он бес минуттай күтіп, қайталап көріңіз.",
        "broken_title": "Бірдеңе бұзылды", "broken": "Бір минуттан кейін қайталап көріңіз.",
        "skip": "Мазмұнға өту", "home": "{host} сайтына өту", "copy_text": "Мәтінді көшіру", "copied": "Көшірілді", "raw": "Безендірусіз ашу", "select": "Мәтін белгіленді, көшіріп алыңыз",
        "ask_title": "Құпиясөз керек", "ask": "Жіберуші бұл сілтемені құпиясөзбен жапқан.", "password": "Құпиясөз", "open": "Ашу",
        "wrong": "Құпиясөз дұрыс емес.",
        "once_title": "Бір рет қана ашылады", "once": "Батырманы басқаннан кейін мазмұны серверден біржола өшіріледі.", "show": "Көрсету",
        "once_note": "Бұл бір реттік сілтеме еді. Мәтін серверден өшіріліп қойды: керек болса, қазір көшіріп алыңыз.",
        "leave_title": "Сілтеме мына жерге апарады", "leave": "Өту", "wrap": "Жолдарды тасымалдау",
    },
}
