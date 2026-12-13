typedef unsigned int choice_t;

int select_value(choice_t choice)
{
    switch (choice) {
    case 0:
        switch (choice) {
        case 0: return 8;
        case (3): return 9;
        default: return 10;
        }
    case (2): return 12;
    default: return 13;
    }
}
