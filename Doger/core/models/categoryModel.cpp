#include "categoryModel.h"

#include <QtSql/QSqlQuery>

CategoryModel::CategoryModel() {}

QVector<Category *> CategoryModel::getCategories()
{
    QVector<Category *> categories;
    QSqlQuery query;
    query.prepare("SELECT id_category, name FROM Categories ORDER By name ASC;");

    query.exec();

    while(query.next()){
        Category *category = new Category();
        category->setId(query.value(0).toInt());
        category->setName(query.value(1).toString());

        categories.append(category);
    }

    return categories;
}
