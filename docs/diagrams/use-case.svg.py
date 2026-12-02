# Generates use-case.svg (KeyFive WMS). Run: python use-case.svg.py
from html import escape
W, H = 1180, 960
cust = ["Sign up (email code)", "Browse and search catalog", "Switch language EN/RU/KK",
        "Place order, pay from balance", "Top up balance by card", "Track or cancel my orders"]
staff = [("Worker", ["Scan barcodes and ship order", "Stock IN by barcode", "See my points / leaderboard"]),
         ("Manager", ["Approve / reject orders", "Invite staff by one-time link", "Manage products, suppliers",
                      "Restock list and reports (Excel/PDF)", "Approve my team's phones"]),
         ("Admin", ["Manage users (role, block)", "Approve staff phones", "Read audit log", "Read payments"])]
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial" font-size="14">',
       '<rect width="100%" height="100%" fill="white"/>',
       '<rect x="230" y="40" width="720" height="900" rx="10" fill="#F7F9FC" stroke="#1F3864" stroke-width="2"/>',
       '<text x="590" y="70" text-anchor="middle" font-size="18" font-weight="bold" fill="#1F3864">KeyFive WMS</text>']
def actor(x, y, name):
    return (f'<g stroke="#222" stroke-width="2" fill="none"><circle cx="{x}" cy="{y-38}" r="12"/>'
            f'<line x1="{x}" y1="{y-26}" x2="{x}" y2="{y+6}"/><line x1="{x-18}" y1="{y-14}" x2="{x+18}" y2="{y-14}"/>'
            f'<line x1="{x}" y1="{y+6}" x2="{x-14}" y2="{y+30}"/><line x1="{x}" y1="{y+6}" x2="{x+14}" y2="{y+30}"/></g>'
            f'<text x="{x}" y="{y+50}" text-anchor="middle" font-weight="bold">{name}</text>')
def uc(cx, cy, label):
    return (f'<ellipse cx="{cx}" cy="{cy}" rx="150" ry="26" fill="white" stroke="#1F3864" stroke-width="1.5"/>'
            f'<text x="{cx}" y="{cy+5}" text-anchor="middle">{escape(label)}</text>')
lines, shapes = [], []
# customer column
cx0, ax0, ay0 = 410, 110, 470
for i, u in enumerate(cust):
    cy = 200 + i * 105
    shapes.append(uc(cx0, cy, u)); lines.append(f'<line x1="{ax0+20}" y1="{ay0-14}" x2="{cx0-150}" y2="{cy}" stroke="#555"/>')
shapes.append(actor(ax0, ay0, "Customer"))
# staff column
cx1, ax1, y = 770, 1070, 120
actor_pos = {}
for name, ucs in staff:
    top = y
    for u in ucs:
        shapes.append(uc(cx1, y, u)); y += 62
    ay = (top + y - 62) // 2 + 14
    actor_pos[name] = ay
    for k in range(len(ucs)):
        lines.append(f'<line x1="{ax1-20}" y1="{ay-14}" x2="{cx1+150}" y2="{top + k*62}" stroke="#555"/>')
    shapes.append(actor(ax1, ay, name))
    y += 40
# generalization: Manager -> Worker, Admin -> Manager (hollow triangle)
for child, parent in (("Manager", "Worker"), ("Admin", "Manager")):
    y1, y2 = actor_pos[child] - 52, actor_pos[parent] + 58
    out.append(f'<line x1="{ax1+45}" y1="{y1}" x2="{ax1+45}" y2="{y2+12}" stroke="#222" stroke-width="1.5"/>'
               f'<polygon points="{ax1+45},{y2} {ax1+38},{y2+14} {ax1+52},{y2+14}" fill="white" stroke="#222" stroke-width="1.5"/>')
out += lines + shapes
out.append('<text x="1100" y="950" text-anchor="end" font-size="11" fill="#666">Manager can do everything a Worker can; Admin everything a Manager can (triangle = inherits).</text>')
out.append('</svg>')
open("use-case.svg", "w", encoding="utf8").write("\n".join(out))
