#ifndef TRIPLIST_H
#define TRIPLIST_H

#include <QObject>

class TripList : public QObject
{
    Q_OBJECT
public:
    explicit TripList(QObject *parent = nullptr);

signals:
};

#endif // TRIPLIST_H
