'''
report_table.py - Page size and tables of the report PDFs: the
backtest report and the live report.

The same file is in oxs/simulation and oxs/risk/post_trade, so that
neither imports the other; change both together (tests/1_unit_test/test_copies.py
checks that they are identical).
'''

# %%
# Constants

# Page size in inches
A4 = (8.27, 11.69)

# %%
# Tables

# Table on an axis
def pdf_table(ax, rows, header, title, col_widths=None):
    """
    Draw a table with a title on an axis, or "none" if there are no rows.

    Parameters
    ----------
    ax : matplotlib Axes
        Axis to draw on.
    rows : list of list
        Table cells.
    header : list of str
        Column labels.
    title : str
        Title above the table.
    col_widths : list of float, optional
        Column widths as fractions of the axis width; equal widths if None.

    Returns
    -------
    None

    Examples
    --------
    >>> import matplotlib.pyplot as plt
    >>> fig, ax = plt.subplots()
    >>> pdf_table(ax, [["SPY", "50.00%"]], ["Symbol", "Weight"], "Target weights")
    >>> len(ax.tables), ax.get_title(loc="left")
    (1, 'Target weights')
    >>> fig, ax = plt.subplots()
    >>> pdf_table(ax, [], ["Checks"], "Checks")
    >>> [t.get_text() for t in ax.texts]
    ['none']
    """

    ax.axis("off")
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    if not rows:
        ax.text(0, 0.9, "none", fontsize=9, transform=ax.transAxes)
        return
    t = ax.table(cellText=rows, colLabels=header, loc="upper left", cellLoc="left", colLoc="left",
                 colWidths=col_widths)
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    t.scale(1, 1.25)
