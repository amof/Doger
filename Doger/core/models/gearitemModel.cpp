#include "gearitemModel.h"
#include "qsqlquery.h"
#include <QMessageBox>
#include <QSqlError>

GearItemModel::GearItemModel() {}

QVector<GearItem *> GearItemModel::getGearItems()
{
    QVector<GearItem *> gearItems;
    QSqlQuery query;
    query.prepare("SELECT Categories.id_category, Categories.name, "
                  "Brands.id_brand, Brands.name, "
                  "GearItems.id_item, GearItems.name, GearItems.weight, GearItems.quantity, "
                  "GearItems.purchaseDate, GearItems.purchasePrice, GearItems.wishList, "
                  "GearItems.urlManufacturer, GearItems.note "
                  "FROM Brands, Categories "
                  "INNER JOIN GearItems ON GearItems.id_category = Categories.id_category AND GearItems.id_brand = Brands.id_brand "
                  "ORDER BY Categories.name, Brands.name, GearItems.name;");

    query.exec();

    while(query.next()){
        GearItem *gearItem = new GearItem();
        Brand *brand = new Brand();
        Category *category = new Category();

        category->setId(query.value(0).toInt());
        category->setName(query.value(1).toString());
        gearItem->setCategory(category);

        brand->setId(query.value(2).toInt());
        brand->setName(query.value(3).toString());
        gearItem->setBrand(brand);

        gearItem->setId(query.value(4).toInt());
        gearItem->setName(query.value(5).toString());
        gearItem->setWeight(query.value(6).toInt());
        gearItem->setQuantity(query.value(7).toInt());
        gearItem->setPurchaseDate(QDate::fromString(query.value(8).toString(), "dd-MM-yy"));
        gearItem->setPurchasePrice(query.value(9).toReal());
        gearItem->setWishList(query.value(10).toBool());
        gearItem->setUlrManufacturer(query.value(11).toString());
        gearItem->setNote(query.value(12).toString());

        gearItems.append(gearItem);
    }

    return gearItems;
}


void GearItemModel::newGearItem(GearItem *gearItem)
{
    QSqlQuery query;
    query.prepare("INSERT INTO GearItems (id_category, id_brand, name, weight, quantity, purchaseDate, purchasePrice, wishList, urlManufacturer, note)"
                  "VALUES (:id_category, :id_brand, :name, :weight, :quantity, :purchaseDate, :purchasePrice, :wishList, :urlManufacturer, :note);");

    query.bindValue(":id_item", gearItem->getId());
    query.bindValue(":id_category", gearItem->getCategory()->getId());
    query.bindValue(":id_brand", gearItem->getBrand()->getId());
    query.bindValue(":name", gearItem->getName());
    query.bindValue(":weight", gearItem->getWeight());
    query.bindValue(":quantity", gearItem->getQuantity());
    query.bindValue(":purchaseDate", gearItem->getPurchaseDate().toString("dd-MM-yy"));
    query.bindValue(":purchasePrice", gearItem->getPurchasePrice());
    query.bindValue(":wishList", gearItem->getWishList());
    query.bindValue(":urlManufacturer", gearItem->getUlrManufacturer());
    query.bindValue(":note", gearItem->getNote());

    query.exec();
}

void GearItemModel::updateGearItem(GearItem *gearItem)
{
    QSqlQuery query;
    query.prepare("UPDATE GearItems "
                  "SET  id_category=:id_category, "
                  "     id_brand=:id_brand, "
                  "     name=:name, "
                  "     weight=:weight, "
                  "     quantity=:quantity, "
                  "     purchaseDate=:purchaseDate, "
                  "     purchasePrice=:purchasePrice, "
                  "     wishList=:wishList, "
                  "     urlManufacturer=:urlManufacturer, "
                  "     note=:note "
                  "WHERE id_item=:id_item;");

    query.bindValue(":id_item", gearItem->getId());
    query.bindValue(":id_category", gearItem->getCategory()->getId());
    query.bindValue(":id_brand", gearItem->getBrand()->getId());
    query.bindValue(":name", gearItem->getName());
    query.bindValue(":weight", gearItem->getWeight());
    query.bindValue(":quantity", gearItem->getQuantity());
    query.bindValue(":purchaseDate", gearItem->getPurchaseDate().toString("dd-MM-yy"));
    query.bindValue(":purchasePrice", gearItem->getPurchasePrice());
    query.bindValue(":wishList", gearItem->getWishList());
    query.bindValue(":urlManufacturer", gearItem->getUlrManufacturer());
    query.bindValue(":note", gearItem->getNote());

    query.exec();
}

void GearItemModel::deleteGearItem(qint32 id)
{
    QSqlQuery query;
    query.prepare("DELETE FROM GearItems WHERE id_item=:id;");
    query.bindValue(":id", id);

    if(!query.exec()) qDebug()<<"Error when deleting gear item: "<< query.lastError();
}
