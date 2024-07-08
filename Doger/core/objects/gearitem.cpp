#include "gearitem.h"

GearItem::GearItem(QObject *parent)
    : QObject{parent}
{
    id = -1;
    category= NULL;
    brand = NULL;
    name = "";
    weight = 0;
    quantity = 0;
    purchaseDate = QDate();
    purchasePrice = 0;
    wishList = false;
    ulrManufacturer = "";
    note = "";
}

qint32 GearItem::getId() const
{
    return id;
}

Category *GearItem::getCategory() const
{
    return category;
}

Brand *GearItem::getBrand() const
{
    return brand;
}

QString GearItem::getName() const
{
    return name;
}

qint32 GearItem::getWeight() const
{
    return weight;
}

qint32 GearItem::getQuantity() const
{
    return quantity;
}

QDate GearItem::getPurchaseDate() const
{
    return purchaseDate;
}

qreal GearItem::getPurchasePrice() const
{
    return purchasePrice;
}

bool GearItem::getWishList() const
{
    return wishList;
}

QString GearItem::getUlrManufacturer() const
{
    return ulrManufacturer;
}

QString GearItem::getNote() const
{
    return note;
}

void GearItem::setId(qint32 newId)
{
    id = newId;
}

void GearItem::setCategory(Category *newCategory)
{
    category = newCategory;
}

void GearItem::setBrand(Brand *newBrand)
{
    brand = newBrand;
}

void GearItem::setName(const QString &newName)
{
    name = newName;
}

void GearItem::setWeight(qint32 newWeight)
{
    weight = newWeight;
}

void GearItem::setQuantity(qint32 newQuantity)
{
    quantity = newQuantity;
}

void GearItem::setPurchaseDate(const QDate &newPurchaseDate)
{
    purchaseDate = newPurchaseDate;
}

void GearItem::setPurchasePrice(qreal newPurchasePrice)
{
    purchasePrice = newPurchasePrice;
}

void GearItem::setWishList(bool newWishList)
{
    wishList = newWishList;
}

void GearItem::setUlrManufacturer(const QString &newUlrManufacturer)
{
    ulrManufacturer = newUlrManufacturer;
}

void GearItem::setNote(const QString &newNote)
{
    note = newNote;
}
