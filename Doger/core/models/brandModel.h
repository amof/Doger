#ifndef BRANDMODEL_H
#define BRANDMODEL_H

#include "core/objects/brand.h"
class BrandModel
{
public:
    BrandModel();

    /**
     * @brief Return the list of brands
     * @return
     */
    static QVector<Brand *> getBrands();
};

#endif // BRANDMODEL_H
