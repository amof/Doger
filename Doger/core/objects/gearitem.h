#ifndef GEARITEM_H
#define GEARITEM_H

#include "core/objects/brand.h"
#include "core/objects/category.h"
#include <QObject>
#include <QDate>

class GearItem : public QObject
{
    Q_OBJECT
public:
    explicit GearItem(QObject *parent = nullptr);

    qint32 getId() const;
    Category *getCategory() const;
    Brand *getBrand() const;
    QString getName() const;
    qint32 getWeight() const;
    qint32 getQuantity() const;
    QDate getPurchaseDate() const;
    qreal getPurchasePrice() const;
    bool getWishList() const;
    QString getUlrManufacturer() const;
    QString getNote() const;

    void setId(qint32 newId);
    void setCategory(Category *newCategory);
    void setBrand(Brand *newBrand);
    void setName(const QString &newName);
    void setWeight(qint32 newWeight);
    void setQuantity(qint32 newQuantity);
    void setPurchaseDate(const QDate &newPurchaseDate);
    void setPurchasePrice(qreal newPurchasePrice);
    void setWishList(bool newWishList);
    void setUlrManufacturer(const QString &newUlrManufacturer);
    void setNote(const QString &newNote);

signals:
private:
    qint32 id;
    Category *category;
    Brand *brand;
    QString name;
    qint32 weight;
    qint32 quantity;
    QDate purchaseDate;
    qreal purchasePrice;
    bool wishList;
    QString ulrManufacturer;
    QString note;
};

#endif // GEARITEM_H
