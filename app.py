import json
import os
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify)
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key-for-training-stand'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///compshop.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Требуется авторизация'
login_manager.login_message_category = 'error'


# ==================== МОДЕЛИ ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100))
    phone = db.Column(db.String(30))
    role = db.Column(db.String(20), default='user')  # user / admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True)
    slug = db.Column(db.String(80), unique=True)
    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    brand = db.Column(db.String(80))
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, default=0)
    specs = db.Column(db.Text, default='{}')  # JSON

    @property
    def specs_dict(self):
        try:
            return json.loads(self.specs or '{}')
        except Exception:
            return {}


class Build(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100))
    total_price = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('BuildItem', backref='build', lazy=True,
                            cascade='all, delete-orphan')


class BuildItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    build_id = db.Column(db.Integer, db.ForeignKey('build.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    product = db.relationship('Product')


class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(80), index=True, nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    product = db.relationship('Product')


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='new')
    total_price = db.Column(db.Float, default=0)
    address = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('OrderItem', backref='order', lazy=True,
                            cascade='all, delete-orphan')
    user = db.relationship('User')


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer)
    price_at_purchase = db.Column(db.Float)
    product = db.relationship('Product')


# ==================== ХЕЛПЕРЫ ====================

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Доступ запрещён', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated


def get_cart_session():
    if 'cart_id' not in session:
        session['cart_id'] = os.urandom(16).hex()
    return session['cart_id']


def check_compatibility(products):
    """products: dict {category_slug: Product}"""
    errors = []
    cpu = products.get('cpu')
    mb = products.get('motherboard')
    ram = products.get('ram')
    psu = products.get('psu')
    case = products.get('case')
    gpu = products.get('gpu')

    if cpu and mb:
        cs, ms = cpu.specs_dict.get('socket'), mb.specs_dict.get('socket')
        if cs and ms and cs != ms:
            errors.append(f"Сокет CPU ({cs}) не совпадает с сокетом платы ({ms})")

    if ram and mb:
        rt, mr = ram.specs_dict.get('ram_type'), mb.specs_dict.get('ram_type')
        if rt and mr and rt != mr:
            errors.append(f"Тип памяти {rt} не подходит к плате ({mr})")

    if mb and case:
        ff = mb.specs_dict.get('form_factor')
        supported = case.specs_dict.get('supported_ff', [])
        if ff and ff not in supported:
            errors.append(f"Форм-фактор платы {ff} не подходит к корпусу")

    if psu:
        total_tdp = 100
        if cpu:
            total_tdp += cpu.specs_dict.get('tdp', 0)
        if gpu:
            total_tdp += gpu.specs_dict.get('tdp', 0)
        watt = psu.specs_dict.get('wattage', 0)
        if watt and watt < total_tdp:
            errors.append(f"Мощность БП ({watt}W) недостаточна (нужно ~{total_tdp}W)")

    return errors


@app.context_processor
def inject_cart_count():
    count = 0
    if 'cart_id' in session:
        count = db.session.query(db.func.coalesce(db.func.sum(CartItem.quantity), 0)) \
            .filter_by(session_id=session['cart_id']).scalar()
    return dict(cart_count=int(count or 0))


# ==================== ПУБЛИЧНЫЕ СТРАНИЦЫ ====================

@app.route('/')
def index():
    categories = Category.query.order_by(Category.id).all()
    popular = Product.query.filter(Product.stock > 0).limit(6).all()
    return render_template('index.html', categories=categories, popular=popular)


@app.route('/catalog')
def catalog():
    category_slug = request.args.get('category')
    brand = request.args.get('brand')
    price_min = request.args.get('price_min', type=float)
    price_max = request.args.get('price_max', type=float)
    search = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)

    query = Product.query
    if category_slug:
        cat = Category.query.filter_by(slug=category_slug).first()
        if cat:
            query = query.filter_by(category_id=cat.id)
    if brand:
        query = query.filter_by(brand=brand)
    if price_min is not None:
        query = query.filter(Product.price >= price_min)
    if price_max is not None:
        query = query.filter(Product.price <= price_max)
    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))

    pagination = query.paginate(page=page, per_page=12)

    categories = Category.query.all()
    brands = [b[0] for b in db.session.query(Product.brand).distinct().all() if b[0]]

    return render_template('catalog.html',
                           products=pagination.items,
                           pagination=pagination,
                           categories=categories,
                           brands=brands,
                           current_category=category_slug,
                           current_brand=brand,
                           price_min=price_min or '',
                           price_max=price_max or '',
                           search=search)


@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash('Товар не найден', 'error')
        return redirect(url_for('catalog'))
    return render_template('product.html', product=product)


# ==================== АУТЕНТИФИКАЦИЯ ====================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        full_name = request.form.get('full_name', '').strip()
        phone = request.form.get('phone', '').strip()

        if not email or '@' not in email:
            flash('Некорректный email', 'error')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Пользователь с таким email уже существует', 'error')
            return redirect(url_for('register'))

        # BUG (учебный): не проверяется длина пароля и наличие цифры.
        # Раскомментируйте блок ниже, чтобы "починить":
        # if len(password) < 8:
        #     flash('Пароль должен быть не менее 8 символов', 'error')
        #     return redirect(url_for('register'))
        # if not any(c.isdigit() for c in password):
        #     flash('Пароль должен содержать хотя бы одну цифру', 'error')
        #     return redirect(url_for('register'))

        user = User(email=email,
                    password_hash=generate_password_hash(password),
                    full_name=full_name,
                    phone=phone,
                    role='user')
        db.session.add(user)
        db.session.commit()
        flash('Регистрация успешна. Войдите в систему.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            flash('Вход выполнен', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('index'))
        flash('Неверный email или пароль', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))


# ==================== КОРЗИНА ====================

@app.route('/cart')
def cart_view():
    sid = get_cart_session()
    items = CartItem.query.filter_by(session_id=sid).all()
    total = sum(i.product.price * i.quantity for i in items)
    return render_template('cart.html', items=items, total=total)


@app.route('/cart/add', methods=['POST'])
def cart_add():
    product_id = request.form.get('product_id', type=int)
    quantity = request.form.get('quantity', 1, type=int)

    if not product_id or quantity < 1:
        flash('Некорректные данные', 'error')
        return redirect(url_for('catalog'))

    product = db.session.get(Product, product_id)
    if not product:
        flash('Товар не найден', 'error')
        return redirect(url_for('catalog'))

    # BUG (учебный): остаток на складе не проверяется.
    # Раскомментируйте блок, чтобы "починить":
    # if product.stock < quantity:
    #     flash(f'На складе только {product.stock} шт.', 'error')
    #     return redirect(url_for('product_detail', product_id=product_id))

    sid = get_cart_session()
    existing = CartItem.query.filter_by(session_id=sid, product_id=product_id).first()
    if existing:
        existing.quantity += quantity
    else:
        db.session.add(CartItem(session_id=sid, product_id=product_id, quantity=quantity))
    db.session.commit()
    flash(f'«{product.name}» добавлен в корзину', 'success')
    return redirect(request.referrer or url_for('catalog'))


@app.route('/cart/update', methods=['POST'])
def cart_update():
    item_id = request.form.get('item_id', type=int)
    quantity = request.form.get('quantity', type=int)
    if item_id is None or quantity is None or quantity < 1:
        flash('Некорректное количество', 'error')
        return redirect(url_for('cart_view'))
    item = db.session.get(CartItem, item_id)
    if item:
        item.quantity = quantity
        db.session.commit()
    return redirect(url_for('cart_view'))


@app.route('/cart/remove', methods=['POST'])
def cart_remove():
    item_id = request.form.get('item_id', type=int)
    item = db.session.get(CartItem, item_id)
    if item:
        db.session.delete(item)
        db.session.commit()
    return redirect(url_for('cart_view'))


# ==================== ЗАКАЗЫ ====================

@app.route('/order/create', methods=['POST'])
@login_required
def create_order():
    address = request.form.get('address', '').strip()
    if not address:
        flash('Укажите адрес доставки', 'error')
        return redirect(url_for('cart_view'))

    sid = get_cart_session()
    cart_items = CartItem.query.filter_by(session_id=sid).all()
    if not cart_items:
        flash('Корзина пуста', 'error')
        return redirect(url_for('cart_view'))

    order = Order(user_id=current_user.id, address=address,
                  status='new', total_price=0)
    db.session.add(order)
    db.session.flush()

    total = 0.0
    for ci in cart_items:
        p = db.session.get(Product, ci.product_id)
        if not p:
            continue
        db.session.add(OrderItem(
            order_id=order.id,
            product_id=p.id,
            quantity=ci.quantity,
            price_at_purchase=p.price,
        ))
        total += p.price * ci.quantity
        p.stock = max(0, p.stock - ci.quantity)

    order.total_price = total

    # BUG (учебный): корзина не очищается после оформления заказа.
    # Раскомментируйте блок, чтобы "починить":
    # for ci in cart_items:
    #     db.session.delete(ci)

    db.session.commit()
    flash(f'Заказ #{order.id} оформлен', 'success')
    return redirect(url_for('profile'))


# ==================== ЛИЧНЫЙ КАБИНЕТ ====================

@app.route('/profile')
@login_required
def profile():
    orders = Order.query.filter_by(user_id=current_user.id) \
        .order_by(Order.created_at.desc()).all()
    builds = Build.query.filter_by(user_id=current_user.id) \
        .order_by(Build.created_at.desc()).all()
    return render_template('profile.html', orders=orders, builds=builds)


# ==================== КОНФИГУРАТОР ====================

@app.route('/configurator')
def configurator():
    categories = Category.query.order_by(Category.id).all()
    products_by_cat = {}
    for cat in categories:
        products_by_cat[cat.slug] = Product.query.filter_by(category_id=cat.id).all()
    return render_template('configurator.html',
                           categories=categories,
                           products_by_cat=products_by_cat)


@app.route('/configurator/save', methods=['POST'])
@login_required
def save_build():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Укажите название сборки', 'error')
        return redirect(url_for('configurator'))

    selections = {}
    for key, val in request.form.items():
        if key.startswith('cat_') and val:
            try:
                selections[key[4:]] = int(val)
            except ValueError:
                continue

    if not selections:
        flash('Выберите хотя бы один компонент', 'error')
        return redirect(url_for('configurator'))

    products = {}
    for slug, pid in selections.items():
        p = db.session.get(Product, pid)
        if p:
            products[slug] = p

    errors = check_compatibility(products)
    if errors:
        flash('Ошибки совместимости: ' + '; '.join(errors), 'error')
        return redirect(url_for('configurator'))

    build = Build(user_id=current_user.id, name=name, total_price=0)
    db.session.add(build)
    db.session.flush()

    total = 0.0
    for slug, p in products.items():
        db.session.add(BuildItem(build_id=build.id, product_id=p.id))
        total += p.price

    build.total_price = total
    db.session.commit()
    flash(f'Сборка «{name}» сохранена', 'success')
    return redirect(url_for('profile'))


@app.route('/api/compatibility-check', methods=['POST'])
def api_compat():
    data = request.get_json() or {}
    selections = data.get('selections', {})
    products = {}
    total = 0.0
    for slug, pid in selections.items():
        try:
            p = db.session.get(Product, int(pid))
        except (ValueError, TypeError):
            continue
        if p:
            products[slug] = p
            total += p.price
    errors = check_compatibility(products)
    return jsonify({
        'compatible': len(errors) == 0,
        'errors': errors,
        'total_price': total,
    })


# ==================== АДМИНКА ====================

@app.route('/admin')
@admin_required
def admin_index():
    return render_template('admin.html',
                           products=Product.query.order_by(Product.id).all(),
                           orders=Order.query.order_by(Order.created_at.desc()).all(),
                           users=User.query.order_by(User.id).all())


@app.route('/admin/orders/<int:order_id>/status', methods=['POST'])
@admin_required
def admin_change_status(order_id):
    status = request.form.get('status')
    allowed = {'new', 'paid', 'assembled', 'shipped', 'delivered', 'cancelled'}
    if status not in allowed:
        flash('Недопустимый статус', 'error')
        return redirect(url_for('admin_index'))
    order = db.session.get(Order, order_id)
    if not order:
        flash('Заказ не найден', 'error')
        return redirect(url_for('admin_index'))
    order.status = status
    db.session.commit()
    flash(f'Статус заказа #{order_id} изменён на {status}', 'success')
    return redirect(url_for('admin_index'))


# ==================== ЗАПУСК ====================

def init_database():
    os.makedirs(app.instance_path, exist_ok=True)
    with app.app_context():
        db.create_all()
        from auto_seed import seed_if_empty
        seed_if_empty()


# Вызывается и при `python app.py`, и при `gunicorn app:app`
init_database()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    app.run(debug=True, host='0.0.0.0', port=port)