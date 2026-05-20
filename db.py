import mysql.connector

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "anvi",
    "database": "spa_db"
}

def get_connection():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as e:
        print(f"[DB ERROR] Could not connect: {e}")
        return None

def log_audit(user_id, action, details=''):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO audit_log (user_id, action, details) VALUES (%s, %s, %s)",
            (user_id, action, details)
        )
        conn.commit()
    except Exception as e:
        print(f"[AUDIT ERROR] {e}")  # never crashes the app
    finally:
        try:
            cursor.close()
            conn.close()
        except:
            pass