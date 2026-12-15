from collections import defaultdict
from datetime import date

from sqlalchemy import func

from ..models import Customer, Order, Weight, Product
from .. import db

VAT_RATE_CHANGE = date(2026, 1, 1)


def get_data_for_pdf(date, customer=None):
    subquery = (
        db.session.query(
            Weight.order_id,
            func.coalesce(func.sum(Weight.quantity), 0).label("delivered")
        )
        .group_by(Weight.order_id)
        .subquery()
    )

    query = db.session.query(
        Order.customer.label("store"),
        Customer.company.label("customer"),
        Customer.address,
        Customer.phone,
        Order.date,
        Customer.note,
        Customer.priority,
        Product.display_name,
        func.coalesce(Order.price, 0).label("price"),
        Order.quantity.label("weight"),
        subquery.c.delivered,
    ) \
    .outerjoin(subquery, Order.id == subquery.c.order_id) \
    .outerjoin(Customer, Order.customer == Customer.customer) \
    .outerjoin(Product, Order.product == Product.product_name) \
    .filter(Order.date == date)\
    .order_by(Customer.priority.asc(), Order.customer.asc(), Order.product.asc())

    # Apply customer filter if customer is provided
    if customer:
        query = query.filter(Customer.customer == customer)

    # Finalize the query
    data = query.all()

    store_dict = defaultdict(lambda: {
        'store': '',
        'customer': '',
        'address': '',
        'phone': '',
        'date': '',
        'note': '',
        'priority': '',
        'order_detail': [],
        'contain_frozen':False,
        'contain_lohi':False,
        'contain_other':False,
        'subtotal_value': 0.0,
        'vat_multiplier': 0.135,
    })

    for order in data:
        store, customer, address, phone, date, note, priority, product, price, weight, delivered = order

        # Convert Decimal and datetime.date to a more friendly format if necessary
        price = float(price) if price is not None else 0.0
        weight = float(weight) if weight is not None else 0.0
        delivered = float(delivered) if delivered is not None else 0.0
        vat_multiplier = 0.135 if date >= VAT_RATE_CHANGE else 0.14
        line_total = round(delivered * price, 2)
        date = date.strftime('%Y-%m-%d')

        if store not in store_dict:
            store_dict[store].update({
                'store': store,
                'customer': customer,
                'address': address,
                'phone': phone,
                'date': date,
                'note': note,
                'priority': priority
            })

        store_dict[store]['order_detail'].append({
            'id': len(store_dict[store]['order_detail']) + 1,
            'product': product,
            'weight': f"{round(weight, 2):.2f}",
            'price': f"{round(price, 2):.2f}",
            'delivered': f"{round(delivered, 2):.2f}",
            'line_total': f"{line_total:.2f}",
        })
        store_dict[store]['subtotal_value'] += line_total
        store_dict[store]['vat_multiplier'] = vat_multiplier
        if product == 'Frozen Lohi Fillet':
            store_dict[store]['contain_frozen_fillet'] = True
        elif 'Frozen' in product:
            store_dict[store]['contain_frozen'] = True
        elif 'Frozen' not in product and 'Lohi' in product:
            store_dict[store]['contain_lohi'] = True
        elif 'Lohi' not in product:
            store_dict[store]['contain_other'] = True

    notes = []
    for store in store_dict.values():
        subtotal = round(store.pop('subtotal_value'), 2)
        taxes = round(subtotal * store.pop('vat_multiplier'), 2)
        total = round(subtotal + taxes, 2)
        store['subtotal'] = f"{subtotal:.2f}"
        store['taxes'] = f"{taxes:.2f}"
        store['total'] = f"{total:.2f}"
        notes.append(store)
    return notes