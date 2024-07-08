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
    static void deleteGearItem(qint32 id);
    static void updateGearItem(GearItem *gearItem);
    static void newGearItem(GearItem *gearItem);
};

#endif // GEARITEMMODEL_H
