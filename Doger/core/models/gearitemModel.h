#ifndef GEARITEMMODEL_H
#define GEARITEMMODEL_H

#include "core/objects/gearitem.h"
class GearItemModel
{
public:
    GearItemModel();

    /**
     * @brief Return the list of gear items
     * @return
     */
    static QVector<GearItem *> getGearItems();
    static void deleteGearItem(qint64 id);
    void UpdateGearItem(GearItem *gearItem);
    void NewGearItem(GearItem *gearItem);
};

#endif // GEARITEMMODEL_H
