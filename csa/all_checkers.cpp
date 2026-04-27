#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

extern "C" void registerMemcpyChecker(clang::ento::CheckerRegistry &);
extern "C" void registerMkdtempChecker(clang::ento::CheckerRegistry &);
extern "C" void registerFreeConstPtrChecker(clang::ento::CheckerRegistry &);
extern "C" void registerInputOverreadChecker(clang::ento::CheckerRegistry &);
extern "C" void registerStrndupWriteChecker(clang::ento::CheckerRegistry &);
extern "C" void registerVaListUninitChecker(clang::ento::CheckerRegistry &);
extern "C" void registerSizeBoundLoadChecker(clang::ento::CheckerRegistry &);
extern "C" void registerFreeMisuseChecker(clang::ento::CheckerRegistry &);

extern "C" const char clang_analyzerAPIVersionString[] =
    CLANG_ANALYZER_API_VERSION_STRING;

extern "C" void clang_registerCheckers(clang::ento::CheckerRegistry &registry)
{
    registerMemcpyChecker(registry);
    registerMkdtempChecker(registry);
    registerFreeConstPtrChecker(registry);
    registerInputOverreadChecker(registry);
    registerStrndupWriteChecker(registry);
    registerVaListUninitChecker(registry);
    registerSizeBoundLoadChecker(registry);
    registerFreeMisuseChecker(registry);
}
