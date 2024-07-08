#include "inventoryTableView.h"
#include "core/models/gearitemModel.h"

enum {
    CATEGORY_NAME,
    BRAND_NAME,
    ITEM_NAME,
    WEIGHT,
    QUANTITY,
    WISH_LIST,
    TOTAL
};

Q_GLOBAL_STATIC_WITH_ARGS(QStringList, HEADERS_NAME,
                          ({
                              "Catégorie",
                              "Marque",
                              "Modèle",
                              "Poids[gr]",
                              "Quantité",
                              "Liste de souhait"
                          }))

InventoryTableView::InventoryTableView(QObject *parent)
    : QAbstractTableModel(parent)
{}

QVariant InventoryTableView::headerData(int section, Qt::Orientation orientation, int role) const
{
    if ( role == Qt::DisplayRole && orientation == Qt::Horizontal)
    {
        return HEADERS_NAME->at(section);
    }

    if ( role == Qt::DisplayRole && orientation == Qt::Vertical)
    {
        return QString::number(section+1);
    }
    return QVariant();
}

int InventoryTableView::rowCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;

    return gearItemsFiltered.size();
}

int InventoryTableView::columnCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;

    return TOTAL;
}

void InventoryTableView::fetchData()
{
    gearItems = GearItemModel::getGearItems();
    resetFilter();
}

QVariant InventoryTableView::data(const QModelIndex &index, int role) const
{
    if (!index.isValid())
        return QVariant();

    if(role == Qt::DisplayRole)
    {
        QString cellText = "";
        switch (index.column()) {
        case CATEGORY_NAME:
            cellText = gearItemsFiltered[index.row()]->getCategory()->getName();
            break;
        case BRAND_NAME:
            cellText = gearItemsFiltered[index.row()]->getBrand()->getName();
            break;
        case ITEM_NAME:
            cellText = gearItemsFiltered[index.row()]->getName();
            break;
        case WEIGHT:
            cellText = QString::number(gearItemsFiltered[index.row()]->getWeight());
            break;
        case QUANTITY:
            cellText = QString::number(gearItemsFiltered[index.row()]->getQuantity());
            break;
        case WISH_LIST:
            cellText = QString::number(gearItemsFiltered[index.row()]->getWishList());
            break;
        default:
            break;
        }
        return cellText;
    }

    return QVariant();
}

GearItem* InventoryTableView::getItemAtIndex(const QModelIndex &index)
{
    return gearItems[index.row()];
}

void InventoryTableView::resetFilter()
{
    beginResetModel();
    gearItemsFiltered = gearItems;
    endResetModel();
}


void InventoryTableView::filter(QString text)
{
    beginResetModel();
    gearItemsFiltered.clear();
    for (qint64 i = 0; i<gearItems.size(); i++)
    {
        if(gearItems.at(i)->getName().contains(text, Qt::CaseInsensitive) ||
           gearItems.at(i)->getBrand()->getName().contains(text, Qt::CaseInsensitive) ||
           gearItems.at(i)->getCategory()->getName().contains(text, Qt::CaseInsensitive))
        {
            gearItemsFiltered.append(gearItems.at(i));
        }
    }
    endResetModel();
}


bool InventoryTableView::removeRows(int row, int count, const QModelIndex &parent)
{
    beginRemoveRows(parent, row, row + count - 1);
    // FIXME: Implement me!
    endRemoveRows();
    return true;
}
