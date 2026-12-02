import streamlit as st
import sqlite3
import hashlib
import pandas as pd
from datetime import datetime

# --- DATABASE SETUP & HELPER FUNCTIONS ---
DB_FILE = "net_banking.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            account_no INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            balance REAL DEFAULT 0.0
        )
    ''')
    # Transactions table
    c.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_no INTEGER NOT NULL,
            tx_type TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT,
            timestamp TEXT NOT NULL,
            FOREIGN KEY (account_no) REFERENCES users (account_no)
        )
    ''')
    # Set starting account number to 100001
    c.execute("INSERT OR IGNORE INTO sqlite_sequence (name, seq) VALUES ('users', 100000)")
    conn.commit()
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def create_account(username, full_name, password, initial_deposit):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    try:
        pw_hash = hash_password(password)
        c.execute(
            "INSERT INTO users (username, full_name, password_hash, balance) VALUES (?, ?, ?, ?)",
            (username, full_name, pw_hash, initial_deposit)
        )
        account_no = c.lastrowid
        if initial_deposit > 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c.execute(
                "INSERT INTO transactions (account_no, tx_type, amount, description, timestamp) VALUES (?, ?, ?, ?, ?)",
                (account_no, "DEPOSIT", initial_deposit, "Initial Account Opening Deposit", now)
            )
        conn.commit()
        return True, f"Account created successfully! Your Account Number is {account_no}."
    except sqlite3.IntegrityError:
        return False, "Username already exists. Please choose another."
    finally:
        conn.close()

def authenticate_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    pw_hash = hash_password(password)
    c.execute(
        "SELECT account_no, full_name, balance FROM users WHERE username = ? AND password_hash = ?",
        (username, pw_hash)
    )
    user = c.fetchone()
    conn.close()
    return user

def get_user_details(account_no):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT account_no, username, full_name, balance FROM users WHERE account_no = ?", (account_no,))
    user = c.fetchone()
    conn.close()
    return user

def update_balance(account_no, amount, tx_type, description):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    if tx_type in ["DEPOSIT", "TRANSFER_IN"]:
        c.execute("UPDATE users SET balance = balance + ? WHERE account_no = ?", (amount, account_no))
    elif tx_type in ["WITHDRAW", "TRANSFER_OUT"]:
        c.execute("UPDATE users SET balance = balance - ? WHERE account_no = ?", (amount, account_no))
        
    c.execute(
        "INSERT INTO transactions (account_no, tx_type, amount, description, timestamp) VALUES (?, ?, ?, ?, ?)",
        (account_no, tx_type, amount, description, now)
    )
    conn.commit()
    conn.close()

def transfer_funds(sender_acc, receiver_acc, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # Check if receiver exists
    c.execute("SELECT full_name FROM users WHERE account_no = ?", (receiver_acc,))
    receiver = c.fetchone()
    if not receiver:
        conn.close()
        return False, "Recipient Account Number does not exist."
    
    # Check sender balance
    c.execute("SELECT balance, full_name FROM users WHERE account_no = ?", (sender_acc,))
    sender = c.fetchone()
    if sender[0] < amount:
        conn.close()
        return False, "Insufficient balance for this transfer."
        
    conn.close()
    
    # Execute transfer
    update_balance(sender_acc, amount, "TRANSFER_OUT", f"Transferred to Acc #{receiver_acc} ({receiver[0]})")
    update_balance(receiver_acc, amount, "TRANSFER_IN", f"Received from Acc #{sender_acc} ({sender[1]})")
    return True, f"Successfully transferred ₹{amount:,.2f} to {receiver[0]} (Acc #{receiver_acc})."

def get_statement(account_no):
    conn = sqlite3.connect(DB_FILE)
    df = pd.read_sql_query(
        "SELECT tx_id AS 'Tx ID', timestamp AS 'Date & Time', tx_type AS 'Type', amount AS 'Amount (₹)', description AS 'Description' FROM transactions WHERE account_no = ? ORDER BY tx_id DESC",
        conn,
        params=(account_no,)
    )
    conn.close()
    return df

# --- STREAMLIT UI & APP LOGIC ---
st.set_page_config(page_title="Shubham Net Bank", page_icon="🏦", layout="centered")
init_db()

# Initialize Session State
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.account_no = None

# ==========================================
# VIEW 1: LOGIN & CREATE ACCOUNT SCREEN
# ==========================================
if not st.session_state.logged_in:
    st.title("🏦 Shubham  Online Banking")
    st.caption("Welcome to Shubham digital banking portal.")

    tab1, tab2 = st.tabs(["🔐 Login", "📝 Create Account"])

    # --- LOGIN TAB ---
    with tab1:
        st.subheader("Access Your Account")
        with st.form("login_form"):
            login_user = st.text_input("Username")
            login_pass = st.text_input("Password", type="password")
            submit_login = st.form_submit_button("Login", use_container_width=True)

            if submit_login:
                if not login_user or not login_pass:
                    st.warning("Please enter both username and password.")
                else:
                    user = authenticate_user(login_user.strip(), login_pass)
                    if user:
                        st.session_state.logged_in = True
                        st.session_state.account_no = user[0]
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")

    # --- CREATE ACCOUNT TAB ---
    with tab2:
        st.subheader("Open a New Bank Account")
        with st.form("register_form"):
            new_name = st.text_input("Full Name")
            new_user = st.text_input("Choose a Username")
            new_pass = st.text_input("Choose a Password", type="password")
            confirm_pass = st.text_input("Confirm Password", type="password")
            init_deposit = st.number_input("Initial Deposit Amount (₹)", min_value=0.0, step=500.0, value=1000.0)
            submit_reg = st.form_submit_button("Create Account", use_container_width=True)

            if submit_reg:
                if not new_name or not new_user or not new_pass:
                    st.warning("All fields are required.")
                elif new_pass != confirm_pass:
                    st.error("Passwords do not match.")
                else:
                    success, msg = create_account(new_user.strip(), new_name.strip(), new_pass, init_deposit)
                    if success:
                        st.success(msg)
                        st.info("Switch to the Login tab to access your account.")
                    else:
                        st.error(msg)

# ==========================================
# VIEW 2: LOGGED-IN BANKING DASHBOARD
# ==========================================
else:
    user_info = get_user_details(st.session_state.account_no)
    acc_no, username, full_name, balance = user_info

    # Sidebar Navigation
    with st.sidebar:
        st.header(f"👋 Hello, {full_name}")
        st.write(f"**Account No:** `{acc_no}`")
        st.divider()
        menu = st.radio(
            "Navigation",
            ["📊 Dashboard & Statement", "💸 Transfer Funds", "➕ Deposit Funds", "➖ Withdraw Funds"]
        )
        st.divider()
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.account_no = None
            st.rerun()

    # Top Balance Banner
    st.title("🏦 SecureNet Dashboard")
    col1, col2 = st.columns(2)
    col1.metric("Account Number", f"#{acc_no}")
    col2.metric("Available Balance", f"₹{balance:,.2f}")
    st.divider()

    # --- 1. DASHBOARD & BANK STATEMENT ---
    if menu == "📊 Dashboard & Statement":
        st.subheader("📄 Bank Statement")
        df_statement = get_statement(acc_no)
        
        if df_statement.empty:
            st.info("No transactions found for this account yet.")
        else:
            st.dataframe(df_statement, use_container_width=True, hide_index=True)
            
            # Download CSV option
            csv = df_statement.to_csv(index=False).encode('utf-8')
            st.download_button(
                label="📥 Download Statement (CSV)",
                data=csv,
                file_name=f"statement_{acc_no}.csv",
                mime="text/csv"
            )

    # --- 2. TRANSFER FUNDS ---
    elif menu == "💸 Transfer Funds":
        st.subheader("💸 Transfer Funds to Another Account")
        with st.form("transfer_form"):
            target_acc = st.number_input("Recipient Account Number", min_value=100001, step=1)
            transfer_amt = st.number_input("Amount to Transfer (₹)", min_value=1.0, step=100.0)
            submit_transfer = st.form_submit_button("Send Money", use_container_width=True)

            if submit_transfer:
                if target_acc == acc_no:
                    st.error("You cannot transfer funds to your own account.")
                else:
