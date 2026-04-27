#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <libxml/tree.h>
#include <libxml/parser.h>
#include <libxml/xinclude.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size == 0)
    {
        return 0;
    }

    size_t len = *(size_t *)data;
    if (len > size - sizeof(size_t))
    {
        len = size - sizeof(size_t);
    }

    xmlDocPtr doc = xmlNewDoc(BAD_CAST "1.0");
    if (doc == NULL)
    {
        return 0;
    }

    xmlNodePtr root = xmlNewNode(NULL, BAD_CAST "root");
    if (root == NULL)
    {
        xmlFreeDoc(doc);
        return 0;
    }
    xmlDocSetRootElement(doc, root);

    char *xml_string = (char *)malloc(len + 1);
    if (xml_string == NULL)
    {
        xmlFreeDoc(doc);
        return 0;
    }
    memcpy(xml_string, data + sizeof(size_t), len);
    xml_string[len] = '\0';

    xmlNodePtr node = xmlParseMemory(xml_string, len);

    if (node != NULL)
    {
        int flags = 0;
        size_t remaining_bytes = size - sizeof(size_t) - len;
        if (remaining_bytes >= sizeof(int))
        {
            flags = *(int *)(data + sizeof(size_t) + len);
        }
        xmlXIncludeProcessTreeFlags(node, flags);
        xmlFreeNode(node);
    }

    free(xml_string);
    xmlFreeDoc(doc);
    return 0;
}
