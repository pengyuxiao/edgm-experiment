_Alignas(int) static _Thread_local unsigned char buffer[sizeof(int)];
unsigned char *thread_buffer(void) { return buffer; }
