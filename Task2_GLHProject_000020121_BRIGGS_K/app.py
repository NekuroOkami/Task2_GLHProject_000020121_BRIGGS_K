"""
This script runs the application using a development server.
It contains the definition of routes and views for the application.
"""

from locale import currency
from math import prod
from tkinter import INSERT
from unittest.mock import DEFAULT
from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from flask_bcrypt import Bcrypt

app = Flask(__name__)
app.secret_key = 'secret_key'
bcrypt = Bcrypt(app)



wsgi_app = app.wsgi_app

def get_db_connection():
    conn = sqlite3.connect('farm_market.db')
    conn.row_factory = sqlite3.Row


    return conn



@app.route('/layout')
def index():
    return render_template("layout.html")


@app.route('/')
def home():
    if session.get('role') == 'Producer':
        return redirect(url_for('producerDashboard'))
    else:
        
        conn = get_db_connection()
        products = conn.execute('''
            SELECT p.*, pr.FarmName
            FROM Products p
            JOIN Producers pr ON p.ProducerID = pr.ProducerID
            ''').fetchall() # Segment is used to get producer data and have it displayed on the home page

        farms = conn.execute('SELECT ProducerID, FarmName FROM Producers').fetchall()
        conn.close()

        return render_template("home.html", products=products, farms=farms)
        

    #Function allows products to be added to the basket
@app.route('/add_to_basket/<int:product_id>', methods=['POST'])
def add_to_basket(product_id):
    if 'basket' not in session:
        session['basket'] ={}

    basket = session['basket']
    product_id_str = str(product_id)
    basket[product_id_str] = basket.get(product_id_str, 0) + 1

    session['basket'] = basket
    return redirect(request.referrer or url_for('home'))


@app.route('/checkout')
def checkout():

    conn = get_db_connection()
    basket_items = []
    total = 0
    user = None
    use_discount = request.form.get('use_discount') == 'yes'

    if 'user_id' in session:
        user = conn.execute('SELECT * FROM Users WHERE UserID = ?',
                            (session['user_id'],)).fetchone()

    if 'basket' in session and session ['basket']:
        for p_id, qty in session ['basket'].items():
            product = conn.execute('SELECT * FROM Products WHERE ProductID = ?', (p_id,)).fetchone()
            if product:
                item_total = product['UnitPrice'] * qty
                if use_discount:
                    total = item_total * 0.9
                else:  
                    total += item_total
                    basket_items.append({'details': product, 'qty': qty, 'item_total': item_total})

        conn.close()
    return render_template('checkout.html', items=basket_items, total=total, user=user)


@app.route('/clear_basket')
def clear_basket():
    session.pop('basket', None) #Simply clears the basket
    return redirect(url_for('checkout'))


@app.route('/confirm_order', methods=['POST'])
def confirm_order():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    total_value = float(request.form.get('total', 0))
    points_earned = int(10 * total_value)
    use_discount = request.form.get('use_discount') == 'yes'

    is_delivery = request.form.get('delivery_marker') == 'yes'
    order_method = 'Delivery' if is_delivery else 'Pickup'

    conn = get_db_connection()

    cur = conn.execute('''
        INSERT INTO Orders (CustomerID, TotalValue, Status, OrderMethod)
        VALUES (?, ?, ?, ?) ''',
        (session['user_id'], total_value, 'Paid', order_method))

    order_id = cur.lastrowid


    for p_id, qty in session ['basket'].items():
        conn.execute('UPDATE Products SET StockLevel = StockLevel - ? WHERE ProductID = ?', (qty, p_id))



    if use_discount:
        conn.execute('UPDATE Users SET LoyaltyPoints = LoyaltyPoints + ? - 100 WHERE UserID = ?',
                     (points_earned, session['user_id']))

    else:
        conn.execute('UPDATE Users SET LoyaltyPoints = LoyaltyPoints + ? WHERE UserID = ?',
                    (points_earned, session['user_id']))

    conn.commit()
    conn.close()
    session.pop('basket', None)
    return redirect(url_for('home'))


# START OF ACCOUNT MANAGEMENT SYSTEM

@app.route('/myAccount')
def myAccount():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    else:
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM Users WHERE UserID = ?', (session['user_id'],)).fetchone()
        conn.close
        return render_template("myAccount.html", user=user)


@app.route('/signup', methods =['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        phone = request.form['phone']

        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
       
        try:
            conn = get_db_connection()
            cur = conn.execute("""
            INSERT INTO Users (Username, PasswordHash, UserRole, Email, PhoneNumber)
            VALUES (?,?,?,?,?)
            """, (username, hashed_pw, role, email, phone))

            user_id = cur.lastrowid 

            if role == 'Producer':
                conn.execute("INSERT INTO Producers (UserID, FarmName, Location) VALUES (?,?,?)",
                             (user_id, f"{username}'s Farm", "Location TBC")) #Provides temporary values for producers so no errors occur

            conn.commit()
            conn.close()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return render_template('signup.html')

    return render_template('signup.html')
             

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM Users WHERE Username = ?", (username,)).fetchone()
        conn.close()

        if user and bcrypt.check_password_hash(user['PasswordHash'], password):
            session['user_id'] = user['UserID']
            session['role'] = user['UserRole']
            return redirect(url_for('home'))


    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# END OF ACCOUNT MANAGEMENT SYSTEM


@app.route('/producer-dashboard', methods=['GET', 'POST'])
def producerDashboard():
    if session.get('role') != 'Producer':
        return redirect(url_for('home'))

    conn = get_db_connection()
    producer = conn.execute('SELECT ProducerID, FarmName, Bio, Location FROM Producers WHERE UserID = ?',
                            (session['user_id'],)).fetchone()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'add':
            conn.execute('INSERT INTO Products (ProducerId, ProductName, UnitPrice, StockLevel, UnitMeasure, BatchID) VALUES (?,?,?,?,?,?)',
                         (producer['ProducerID'],
                          request.form['product_name'],
                          request.form['price'],
                          request.form['stock'],
                          request.form['measure'],
                          request.form['batch']))

        elif action == 'update':
            product_id = request.form.get('product_id')
            conn.execute('''UPDATE Products SET ProductName = ?, UnitPrice = ?, StockLevel = ?, UnitMeasure = ?, BatchID = ?
                            WHERE ProductID = ? AND ProducerID = ?''',
                           (request.form['product_name'],
                            request.form['price'],
                            request.form['stock'],
                            request.form['measure'],
                            request.form['batch'],
                            product_id,
                            producer['ProducerID']))

        elif action == 'delete':
            product_id = request.form.get('product_id')
            conn.execute('DELETE FROM Products WHERE ProductID = ? AND ProducerID = ?',
                         (product_id, producer['ProducerID']))

        elif 'farm_name' in request.form:
            conn.execute('UPDATE Producers SET FarmName = ?, Bio = ?, Location = ? WHERE UserID = ?',
                        (request.form['farm_name'], 
                         request.form['bio'], 
                         request.form['location'], 
                         session['user_id']))

        conn.commit()
        return redirect(url_for('producerDashboard'))

    products = conn.execute('SELECT * FROM Products WHERE ProducerID = ?', (producer['ProducerID'],)).fetchall()
    conn.close()
    return render_template("producerDashboard.html", producer=producer, products=products)


#Function makes it so all farms that have been created can be viewed without needing to make a html page for each of them
@app.route('/farm/<int:id>')
def farmArea(id):
    conn = get_db_connection()
    farm = conn.execute('SELECT * FROM Producers WHERE ProducerID = ?', (id,)).fetchone()

    farm_products = conn.execute('SELECT * FROM Products WHERE ProducerID = ?', (id,)).fetchall()
    conn.close()

    if farm is None:
            return "Farm not found", 404

    return render_template('farmArea.html', farm=farm, products=farm_products)


if __name__ == '__main__':
    import os
    HOST = os.environ.get('SERVER_HOST', 'localhost')
    try:
        PORT = int(os.environ.get('SERVER_PORT', '5555'))
    except ValueError:
        PORT = 5555
    app.run(HOST, PORT)


