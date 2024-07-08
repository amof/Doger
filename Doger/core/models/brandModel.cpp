#include "brandModel.h"

#include <QtSql/QSqlQuery>

BrandModel::BrandModel() {}

QVector<Brand *> BrandModel::getBrands()
{
    QVector<Brand *> brands;
    QSqlQuery query;
    query.prepare("SELECT id_brand, name FROM Brands ORDER By name ASC;");

    query.exec();

    while(query.next()){
        Brand *brand = new Brand();
        brand->setId(query.value(0).toInt());
        brand->setName(query.value(1).toString());

        brands.append(brand);
    }

    return brands;
}
