#ifndef INVENTORYTABLEVIEW_H
#define INVENTORYTABLEVIEW_H

#include "core/objects/gearitem.h"
#include <QAbstractTableModel>

class InventoryTableView : public QAbstractTableModel
{
    Q_OBJECT

public:
    explicit InventoryTableView(QObject *parent = nullptr);

    // Header:
    QVariant headerData(int section,
                        Qt::Orientation orientation,
                        int role = Qt::DisplayRole) const override;

    // Basic functionality:
    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    int columnCount(const QModelIndex &parent = QModelIndex()) const override;

    // Fetch data:
    void fetchData();

    GearItem* getItemAtIndex(const QModelIndex &index);

    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;

    // Remove data:
    bool removeRows(int row, int count, const QModelIndex &parent = QModelIndex()) override;

    void resetFilter();
    void filter(QString text);
private:
    QVector<GearItem*> gearItems;
    QVector<GearItem*> gearItemsFiltered;
};

#endif // INVENTORYTABLEVIEW_H
