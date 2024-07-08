#ifndef ITEMDETAILS_H
#define ITEMDETAILS_H

#include "core/objects/gearitem.h"
#include <QWidget>

namespace Ui {
class ItemDetails;
}

class ItemDetails : public QWidget
{
    Q_OBJECT

public:
    explicit ItemDetails(QWidget *parent = nullptr);
    ~ItemDetails();
    void setItem(GearItem *item);
    void updateBrandsCategories();
    void newItem();

signals:
    void dbOperationPerformed();

private:
    Ui::ItemDetails *ui;
    GearItem *gearItem;
    QVector<Brand*> brands;
    QVector<Category*> categories;
    void updateView();
    void connectToModel();
};

#endif // ITEMDETAILS_H
