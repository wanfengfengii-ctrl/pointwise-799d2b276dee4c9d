from html import escape

from review.book import read_book
from workshop_data import Problem, positive_integer
from workshop_http import link


def lookup_book(db, number):
    number = positive_integer(number, 'book')
    book = read_book(db, number)
    if book is None:
        raise Problem(404, 'book_missing', '没有此讲评册')
    return book


def render_book(book):
    release = book['release']
    cells = ', '.join(str(cell) for cell in release['targets'])
    strokes = ''.join(
        f'<li>第 {stroke["sequence"]} 笔 · 格 {stroke["cell"]} · 刷具 {escape(stroke["brush"])} · '
        + link('/receipt', stroke['operation'], session=stroke['session'], operation=stroke['operation']) + '</li>'
        for stroke in book['strokes']
    )
    body = (f'<section><h2>讲评册 {book["book"]}</h2><p>场次 {escape(book["session"])} · '
            f'修订 {escape(release["revision"])} · {escape(release["glaze_label"])}</p>'
            f'<p>目标格 {cells} · 覆盖 {book["coverage"]} 格</p>'
            f'<p>{escape(book["notes"])}</p><h3>实际试涂</h3><ol>{strokes}</ol>')
    wet = book.get('wet')
    if wet is not None:
        presses = ''.join(_floor(book, press) for press in wet['presses'])
        body += (f'<h3>湿印对照</h3><p>湿印格 {wet["wet_cell"]} · 已核 {len(wet["verified"])} 笔</p>'
                 f'<ol>{presses}</ol>')
    return body + '</section>'


def _floor(book, press):
    session = book['session']
    press_link = link('/wet-press-receipt', press['operation'], session=session, operation=press['operation'])
    coat_link = link('/receipt', press['coat'], session=session, operation=press['coat'])
    return (f'<li>实压 {press_link} · 格 {press["cell"]} · 底涂 {coat_link} · '
            f'所据历时 {_duration(press["duration"])}</li>')


def _duration(duration):
    low, high = duration.get('lo'), duration.get('hi')
    if duration.get('exact') and low is not None:
        return f'{low} 秒'
    if low is not None and high is not None:
        if low == high:
            return f'{low} 秒'
        return f'{low}–{high} 秒'
    return '待定'
