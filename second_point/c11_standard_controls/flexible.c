struct packet { unsigned int size; unsigned char data[]; };
unsigned int packet_size(const struct packet *p) { return p->size; }
