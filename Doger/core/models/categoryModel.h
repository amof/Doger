#ifndef CATEGORYMODEL_H
#define CATEGORYMODEL_H

#include "core/objects/category.h"
class CategoryModel
{
public:
    CategoryModel();

    /**
     * @brief Return the list of categories
     * @return
     */
    static QVector<Category *> getCategories();
};

#endif // CATEGORYMODEL_H
