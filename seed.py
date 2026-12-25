import json
from werkzeug.security import generate_password_hash
from app import app, db, User, Category, Product, Order, OrderItem, Build, BuildItem


CATEGORIES = [
    ('Процессоры', 'cpu'),
    ('Материнские платы', 'motherboard'),
    ('Оперативная память', 'ram'),
    ('Видеокарты', 'gpu'),
    ('Накопители', 'storage'),
    ('Блоки питания', 'psu'),
    ('Корпуса', 'case'),
    ('Охлаждение', 'cooler'),
]

PRODUCTS = {
    'cpu': [
        ('Intel Core i5-13600K', 'Intel', 28000, 10, {'socket': 'LGA1700', 'tdp': 125}),
        ('Intel Core i7-13700K', 'Intel', 40000, 5, {'socket': 'LGA1700', 'tdp': 125}),
        ('AMD Ryzen 5 7600X', 'AMD', 22000, 8, {'socket': 'AM5', 'tdp': 105}),
        ('AMD Ryzen 7 7700X', 'AMD', 32000, 6, {'socket': 'AM5', 'tdp': 105}),
    ],
    'motherboard': [
        ('ASUS ROG STRIX Z790-A', 'ASUS', 25000, 7, {'socket': 'LGA1700', 'ram_type': 'DDR5', 'form_factor': 'ATX'}),
        ('MSI PRO B760M', 'MSI', 12000, 12, {'socket': 'LGA1700', 'ram_type': 'DDR4', 'form_factor': 'Micro-ATX'}),
        ('Gigabyte X670 AORUS', 'Gigabyte', 30000, 5, {'socket': 'AM5', 'ram_type': 'DDR5', 'form_factor': 'ATX'}),
        ('ASRock B650M', 'ASRock', 15000, 9, {'socket': 'AM5', 'ram_type': 'DDR5', 'form_factor': 'Micro-ATX'}),
    ],
    'ram': [
        ('Kingston 16GB DDR4', 'Kingston', 4000, 20, {'ram_type': 'DDR4', 'size_gb': 16}),
        ('Corsair 32GB DDR5', 'Corsair', 12000, 10, {'ram_type': 'DDR5', 'size_gb': 32}),
        ('G.Skill 16GB DDR5', 'G.Skill', 8000, 15, {'ram_type': 'DDR5', 'size_gb': 16}),
        ('Crucial 32GB DDR4', 'Crucial', 7000, 12, {'ram_type': 'DDR4', 'size_gb': 32}),
    ],
    'gpu': [
        ('NVIDIA RTX 4060', 'NVIDIA', 35000, 8, {'tdp': 115}),
        ('NVIDIA RTX 4070', 'NVIDIA', 60000, 4, {'tdp': 200}),
        ('AMD RX 7600', 'AMD', 30000, 6, {'tdp': 165}),
        ('NVIDIA RTX 4090', 'NVIDIA', 180000, 2, {'tdp': 450}),
    ],
    'storage': [
        ('Samsung 980 1TB SSD', 'Samsung', 8000, 20, {'type': 'SSD', 'capacity_gb': 1000}),
        ('Kingston A2000 500GB', 'Kingston', 4500, 25, {'type': 'SSD', 'capacity_gb': 500}),
        ('Seagate Barracuda 2TB', 'Seagate', 6000, 15, {'type': 'HDD', 'capacity_gb': 2000}),
    ],
    'psu': [
        ('be quiet! System Power 500W', 'be quiet', 5000, 10, {'wattage': 500}),
        ('Corsair RM750 750W', 'Corsair', 12000, 8, {'wattage': 750}),
        ('Seasonic Prime 1000W', 'Seasonic', 20000, 5, {'wattage': 1000}),
    ],
    'case': [
        ('NZXT H510', 'NZXT', 8000, 10, {'supported_ff': ['ATX', 'Micro-ATX', 'Mini-ITX']}),
        ('Cooler Master Q300L', 'Cooler Master', 5000, 15, {'supported_ff': ['Micro-ATX', 'Mini-ITX']}),
        ('Fractal Meshify 2', 'Fractal', 15000, 6, {'supported_ff': ['ATX', 'Micro-ATX', 'Mini-ITX']}),
    ],
    'cooler': [
        ('Noctua NH-D15', 'Noctua', 10000, 8, {}),
        ('Cooler Master Hyper 212', 'Cooler Master', 4000, 20, {}),
        ('Corsair H100i AIO', 'Corsair', 15000, 5, {}),
    ],
}


def seed():
    with app.app_context():
        db.drop_all()
        db.create_all()

        # Категории
        cat_objs = {}
        for name, slug in CATEGORIES:
            c = Category(name=name, slug=slug)
            db.session.add(c)
            cat_objs[slug] = c
        db.session.flush()

        # Товары
        all_products = {}
        for slug, items in PRODUCTS.items():
            cat = cat_objs[slug]
            all_products[slug] = []
            for name, brand, price, stock, specs in items:
                p = Product(
                    category_id=cat.id,
                    name=name,
                    brand=brand,
                    price=price,
                    stock=stock,
                    specs=json.dumps(specs),
                )
                db.session.add(p)
                db.session.flush()
                all_products[slug].append(p)

        # Пользователи
        admin = User(
            email='admin@test.local',
            password_hash=generate_password_hash('admin123'),
            full_name='Администратор',
            phone='+7 900 000-00-00',
            role='admin',
        )
        user1 = User(
            email='user1@test.local',
            password_hash=generate_password_hash('user123'),
            full_name='Иван Иванов',
            phone='+7 900 111-11-11',
            role='user',
        )
        user2 = User(
            email='user2@test.local',
            password_hash=generate_password_hash('user123'),
            full_name='Пётр Петров',
            phone='+7 900 222-22-22',
            role='user',
        )
        db.session.add_all([admin, user1, user2])
        db.session.flush()

        # Демо-заказы для user1
        for status in ['new', 'paid', 'delivered']:
            order = Order(user_id=user1.id, status=status,
                          address='г. Москва, ул. Тестовая, д. 1',
                          total_price=0)
            db.session.add(order)
            db.session.flush()
            p1 = all_products['cpu'][0]
            p2 = all_products['ram'][0]
            db.session.add(OrderItem(order_id=order.id, product_id=p1.id,
                                     quantity=1, price_at_purchase=p1.price))
            db.session.add(OrderItem(order_id=order.id, product_id=p2.id,
                                     quantity=2, price_at_purchase=p2.price))
            order.total_price = p1.price + p2.price * 2

        # Демо-сборка для user1
        build = Build(user_id=user1.id, name='Игровая сборка', total_price=0)
        db.session.add(build)
        db.session.flush()
        for slug in ['cpu', 'motherboard', 'ram']:
            p = all_products[slug][0]
            db.session.add(BuildItem(build_id=build.id, product_id=p.id))
            build.total_price += p.price

        db.session.commit()
        print('✅ База данных заполнена тестовыми данными')
        print('   admin@test.local / admin123')
        print('   user1@test.local / user123')
        print('   user2@test.local / user123')


if __name__ == '__main__':
    seed()