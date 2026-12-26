"""One look for the Excel workbook and the Power BI report."""
FONT = "Segoe UI"
NAVY, BLUE, PALEBLUE = "#0E3D7E", "#257DE0", "#B6D5F8"
INK, MUTED, HAIR, PAGE, WHITE = "#191919", "#5B6470", "#E3E8EF", "#F3F6FA", "#FFFFFF"
GREEN, AMBER, RED, GREY = "#0AAC23", "#FBB315", "#DC3C3D", "#98A2B3"
STATUS = {"Active": GREEN, "Overdue": AMBER, "Lapsed": RED, "One-time buyer": GREY, "Store stopped buying": "#5B6470"}
# light fill and dark text for a status label
PILL = {"Active": ("#DFF5E3", "#006C10"), "Overdue": ("#FFF0CC", "#7A5200"), "Lapsed": ("#FBE1E1", "#A32021"), "One-time buyer": ("#EAEDF1", "#475467")}
