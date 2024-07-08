#ifndef INVENTORYPAGE_H
#define INVENTORYPAGE_H

#include "core/viewModels/inventoryTableView.h"
#include <QWidget>

namespace Ui {
class InventoryPage;
}

class InventoryPage : public QWidget
{
    Q_OBJECT

public:
    explicit InventoryPage(QWidget *parent = nullptr);
    ~InventoryPage();

private:
    Ui::InventoryPage *ui;
    InventoryTableView inventoryTableView;
    QModelIndex previousIndex;
};

#endif // INVENTORYPAGE_H
