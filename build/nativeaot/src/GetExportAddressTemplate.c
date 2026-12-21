#include <ics/NativeAot/loader/nativeaot.h>

#include <stdint.h>
#include <string.h>

typedef struct
{
    const char *Name;
    void *Address;
} IcsExportEntry;

#if defined(ICS_NATIVEAOT_IMAGE_FULL) || defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)
extern void InitializeModules(void *osModule, void **modules, int moduleCount, void **classlibFunctions, int classlibCount);
extern void RhThrowHwEx(void);
extern void RhThrowEx(void);
extern void RhRethrow(void);
extern void RhpCidResolve(void);
extern void RhExceptionHandling_FailedAllocation(void);
extern int32_t RhpCalculateStackTraceWorker(void* pOutputBuffer, uint32_t outputBufferLength, void* pAddressInCurrentFrame);
extern void ProcessFinalizers(void);
extern void GetRuntimeException(void);
extern void RuntimeFailFast(void);
extern void ThreadEntryPoint(void);
extern void AppendExceptionStackFrame(void);
extern void GetSystemArrayEEType(void);
extern void OnFirstChanceException(void);
extern void OnUnhandledException(void);
#ifdef FEATURE_OBJCMARSHAL
extern void ObjectiveCMarshalTryGetTaggedMemory(void);
extern void ObjectiveCMarshalGetIsTrackedReferenceCallback(void);
extern void ObjectiveCMarshalGetOnEnteredFinalizerQueueCallback(void);
extern void ObjectiveCMarshalGetUnhandledExceptionPropagationHandler(void);
#endif
#endif

#if defined(ICS_NATIVEAOT_IMAGE_FULL) || defined(ICS_NATIVEAOT_IMAGE_USERAPP)
extern int __managed__Main(int argc, char **argv);
extern const uint8_t g_compilerEmbeddedSettingsBlob[];
extern const uint8_t g_compilerEmbeddedKnobsBlob[];
#endif

#if defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)
extern void __managed__Startup(void);
#endif

static const IcsExportEntry g_exportTable[] = {
#if defined(ICS_NATIVEAOT_IMAGE_FULL) || defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)
    {"InitializeModules", (void *)&InitializeModules},
    {"RhThrowHwEx", (void *)&RhThrowHwEx},
    {"RhThrowEx", (void *)&RhThrowEx},
    {"RhRethrow", (void *)&RhRethrow},
    {"RhpCidResolve", (void *)&RhpCidResolve},
    {"RhExceptionHandling_FailedAllocation", (void *)&RhExceptionHandling_FailedAllocation},
    {"RhpCalculateStackTraceWorker", (void *)&RhpCalculateStackTraceWorker},
    {"ProcessFinalizers", (void *)&ProcessFinalizers},
    {"GetRuntimeException", (void *)&GetRuntimeException},
    {"RuntimeFailFast", (void *)&RuntimeFailFast},
    {"ThreadEntryPoint", (void *)&ThreadEntryPoint},
    {"AppendExceptionStackFrame", (void *)&AppendExceptionStackFrame},
    {"GetSystemArrayEEType", (void *)&GetSystemArrayEEType},
    {"OnFirstChanceException", (void *)&OnFirstChanceException},
    {"OnUnhandledException", (void *)&OnUnhandledException},
#ifdef FEATURE_OBJCMARSHAL
    {"ObjectiveCMarshalTryGetTaggedMemory", (void *)&ObjectiveCMarshalTryGetTaggedMemory},
    {"ObjectiveCMarshalGetIsTrackedReferenceCallback", (void *)&ObjectiveCMarshalGetIsTrackedReferenceCallback},
    {"ObjectiveCMarshalGetOnEnteredFinalizerQueueCallback", (void *)&ObjectiveCMarshalGetOnEnteredFinalizerQueueCallback},
    {"ObjectiveCMarshalGetUnhandledExceptionPropagationHandler", (void *)&ObjectiveCMarshalGetUnhandledExceptionPropagationHandler},
#endif
#endif

#if defined(ICS_NATIVEAOT_IMAGE_FULL) || defined(ICS_NATIVEAOT_IMAGE_USERAPP)
    {"__managed__Main", (void *)&__managed__Main},
    {"g_compilerEmbeddedSettingsBlob", (void *)&g_compilerEmbeddedSettingsBlob},
    {"g_compilerEmbeddedKnobsBlob", (void *)&g_compilerEmbeddedKnobsBlob},
#endif

#if defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)
    {"__managed__Startup", (void *)&__managed__Startup},
#endif

#if !defined(ICS_NATIVEAOT_IMAGE_FULL) && !defined(ICS_NATIVEAOT_IMAGE_FROZENCORE) && !defined(ICS_NATIVEAOT_IMAGE_USERAPP)
#error "ICS NativeAOT image kind is not defined"
#endif
#if (defined(ICS_NATIVEAOT_IMAGE_FULL) && defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)) || \
    (defined(ICS_NATIVEAOT_IMAGE_FULL) && defined(ICS_NATIVEAOT_IMAGE_USERAPP)) || \
    (defined(ICS_NATIVEAOT_IMAGE_FROZENCORE) && defined(ICS_NATIVEAOT_IMAGE_USERAPP))
#error "Only one ICS NativeAOT image kind can be defined"
#endif
};

void *ics_user_get_export_address(const char *name)
{
    if (name == NULL)
        return NULL;

    for (size_t i = 0; i < (sizeof(g_exportTable) / sizeof(g_exportTable[0])); ++i)
    {
        if ((g_exportTable[i].Name != NULL) && (strcmp(g_exportTable[i].Name, name) == 0))
            return g_exportTable[i].Address;
    }

    return NULL;
}