# 🖥️ Компьютерный супермаркет — тестовый стенд

Учебный интернет-магазин компьютерных комплектующих для практики тестирования.

## 🚀 Запуск

```bash
git clone <your-repo-url>
cd computer-supermarket
python -m venv venv
source venv/bin/activate          # Linux/macOS
# venv\Scripts\activate           # Windows
pip install -r requirements.txt
python seed.py                    # заполнить БД тестовыми данными
python app.py                     # запустить сервер