from app import app, db
from auto_seed import seed_if_empty


def seed():
    with app.app_context():
        db.drop_all()
        db.create_all()
        seed_if_empty()
        print('   admin@test.local / admin123')
        print('   user1@test.local / user123')
        print('   user2@test.local / user123')


if __name__ == '__main__':
    seed()