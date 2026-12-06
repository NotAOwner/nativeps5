// Hardware ray tracing test for KosmicKrisp (nps5): VK_KHR_acceleration_structure + VK_KHR_ray_query.
//   rt_test <dir with rt.spv and rt.noopaque.spv>
// Builds a bottom-level structure (an indexed quad of two triangles at z = 0, a second geometry with one
// triangle at z = 5) and a top-level one with two instances (identity, custom index 5; translated by +10 in x,
// custom index 9), traces rays from z = -1 along +z through a compute shader and checks the hits.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define CHECK(x) do { VkResult r_ = (x); if (r_ != VK_SUCCESS) { fprintf(stderr, "%s:%d: %s = %d\n", __FILE__, __LINE__, #x, r_); exit(2); } } while (0)

static VkDevice dev;
static VkPhysicalDevice phys;
static const char* dir;
static PFN_vkCreateAccelerationStructureKHR pCreateAS;
static PFN_vkGetAccelerationStructureBuildSizesKHR pSizes;
static PFN_vkGetAccelerationStructureDeviceAddressKHR pAddr;
static PFN_vkCmdBuildAccelerationStructuresKHR pBuild;
static PFN_vkGetBufferDeviceAddress pBda;

static uint32_t memType(uint32_t bits, VkMemoryPropertyFlags want) {
    VkPhysicalDeviceMemoryProperties p; vkGetPhysicalDeviceMemoryProperties(phys, &p);
    for (uint32_t i = 0; i < p.memoryTypeCount; i++) if ((bits & (1u << i)) && (p.memoryTypes[i].propertyFlags & want) == want) return i;
    fprintf(stderr, "no memory type\n"); exit(2);
}
typedef struct { VkBuffer buf; VkDeviceMemory mem; void* map; VkDeviceAddress addr; VkDeviceSize size; } Buf;
static Buf mk(VkDeviceSize size, VkBufferUsageFlags usage) {
    Buf b = {0}; b.size = size;
    VkBufferCreateInfo ci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, size, usage | VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT, VK_SHARING_MODE_EXCLUSIVE};
    CHECK(vkCreateBuffer(dev, &ci, NULL, &b.buf));
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, b.buf, &mr);
    VkMemoryAllocateFlagsInfo fi = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO, NULL, VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT};
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, &fi, mr.size, memType(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)};
    CHECK(vkAllocateMemory(dev, &ai, NULL, &b.mem)); CHECK(vkBindBufferMemory(dev, b.buf, b.mem, 0));
    CHECK(vkMapMemory(dev, b.mem, 0, VK_WHOLE_SIZE, 0, &b.map)); memset(b.map, 0, size);
    VkBufferDeviceAddressInfo di = {VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, NULL, b.buf};
    b.addr = pBda(dev, &di);
    return b;
}
static VkShaderModule load(const char* name) {
    char path[1024]; snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE* f = fopen(path, "rb"); if (!f) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    uint32_t* w = malloc(sz); if (fread(w, 1, sz, f) != (size_t)sz) exit(2); fclose(f);
    VkShaderModuleCreateInfo ci = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sz, w};
    VkShaderModule m; CHECK(vkCreateShaderModule(dev, &ci, NULL, &m)); free(w); return m;
}
typedef struct { VkAccelerationStructureKHR as; Buf store; VkDeviceAddress addr; } AS;
static AS mkAS(VkAccelerationStructureTypeKHR type, VkDeviceSize size) {
    AS a; a.store = mk(size, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR);
    VkAccelerationStructureCreateInfoKHR ci = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_CREATE_INFO_KHR, NULL, 0, a.store.buf, 0, size, type};
    CHECK(pCreateAS(dev, &ci, NULL, &a.as));
    VkAccelerationStructureDeviceAddressInfoKHR di = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR, NULL, a.as};
    a.addr = pAddr(dev, &di); return a;
}
typedef struct { float m[3][4]; uint32_t customMask; uint32_t sbtFlags; uint64_t ref; } Inst;

static int run(const char* shader, const char* label, int expectNoneForUnopaque) {
    (void)expectNoneForUnopaque;
    // geometry
    float verts[] = {0,0,0, 1,0,0, 0,1,0, 1,1,0,   0,0,5, 1,0,5, 0,1,5};
    uint32_t idx[] = {0, 1, 2, 1, 3, 2};
    Buf vb = mk(sizeof verts, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
    memcpy(vb.map, verts, sizeof verts);
    Buf ib = mk(sizeof idx, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
    memcpy(ib.map, idx, sizeof idx);
    VkAccelerationStructureGeometryKHR geoms[2] = {0};
    for (int g = 0; g < 2; g++) {
        geoms[g].sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR;
        geoms[g].geometryType = VK_GEOMETRY_TYPE_TRIANGLES_KHR;
        geoms[g].flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
        VkAccelerationStructureGeometryTrianglesDataKHR* t = &geoms[g].geometry.triangles;
        t->sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR;
        t->vertexFormat = VK_FORMAT_R32G32B32_SFLOAT; t->vertexData.deviceAddress = vb.addr; t->vertexStride = 12;
        if (g == 0) { t->maxVertex = 3; t->indexType = VK_INDEX_TYPE_UINT32; t->indexData.deviceAddress = ib.addr; }
        else { t->maxVertex = 2; t->indexType = VK_INDEX_TYPE_NONE_KHR; }
    }
    VkAccelerationStructureBuildRangeInfoKHR ranges[2] = {{2, 0, 0, 0}, {1, 4 * 12, 0, 0}}; // primitiveCount, primitiveOffset, firstVertex, transformOffset
    uint32_t maxPrims[2] = {2, 1};
    VkAccelerationStructureBuildGeometryInfoKHR bi = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    bi.type = VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR; bi.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
    bi.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR; bi.geometryCount = 2; bi.pGeometries = geoms;
    VkAccelerationStructureBuildSizesInfoKHR sz = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    pSizes(dev, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &bi, maxPrims, &sz);
    printf("[%s] blas sizes: as %llu scratch %llu\n", label, (unsigned long long)sz.accelerationStructureSize, (unsigned long long)sz.buildScratchSize);
    AS blas = mkAS(VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR, sz.accelerationStructureSize);
    Buf scratch = mk(sz.buildScratchSize + 256, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    bi.dstAccelerationStructure = blas.as; bi.scratchData.deviceAddress = (scratch.addr + 255) & ~255ull;

    Inst inst[2] = {0};
    inst[0].m[0][0] = inst[0].m[1][1] = inst[0].m[2][2] = 1; inst[0].customMask = 5 | (0xffu << 24); inst[0].ref = blas.addr;
    inst[1].m[0][0] = inst[1].m[1][1] = inst[1].m[2][2] = 1; inst[1].m[0][3] = 10; inst[1].customMask = 9 | (0xffu << 24); inst[1].ref = blas.addr;
    Buf instb = mk(sizeof inst, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
    memcpy(instb.map, inst, sizeof inst);
    VkAccelerationStructureGeometryKHR tg = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
    tg.geometryType = VK_GEOMETRY_TYPE_INSTANCES_KHR; tg.flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
    tg.geometry.instances.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
    tg.geometry.instances.data.deviceAddress = instb.addr;
    VkAccelerationStructureBuildGeometryInfoKHR ti = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    ti.type = VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR; ti.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
    ti.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR; ti.geometryCount = 1; ti.pGeometries = &tg;
    uint32_t tmax = 2; VkAccelerationStructureBuildSizesInfoKHR tsz = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    pSizes(dev, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &ti, &tmax, &tsz);
    AS tlas = mkAS(VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR, tsz.accelerationStructureSize);
    Buf scratch2 = mk(tsz.buildScratchSize + 256, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    ti.dstAccelerationStructure = tlas.as; ti.scratchData.deviceAddress = (scratch2.addr + 255) & ~255ull;
    VkAccelerationStructureBuildRangeInfoKHR trange = {2, 0, 0, 0};

    // rays: hit q0 of inst 0, hit inst 1, miss, hit the far triangle only (x 0.1,y 0.1 hits z=0 first), hit second tri of quad
    enum { NR = 5 };
    float rays[NR][4] = {{0.25f, 0.25f, -1, 0}, {10.25f, 0.25f, -1, 0}, {5, 5, -1, 0}, {0.1f, 0.1f, -1, 0}, {0.75f, 0.75f, -1, 0}};
    // the last ray is inside the quad's second triangle (0.75,0.75 is on the far side of the diagonal x+y=1)
    Buf rb = mk(sizeof rays, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT); memcpy(rb.map, rays, sizeof rays);
    Buf ob = mk(NR * 16, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);

    VkDescriptorSetLayoutBinding bind[3] = {
        {0, VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL},
        {1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL},
        {2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo lci = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 3, bind};
    VkDescriptorSetLayout dsl; CHECK(vkCreateDescriptorSetLayout(dev, &lci, NULL, &dsl));
    VkPipelineLayoutCreateInfo plci = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &dsl};
    VkPipelineLayout pl; CHECK(vkCreatePipelineLayout(dev, &plci, NULL, &pl));
    VkComputePipelineCreateInfo pci = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pci.stage = (VkPipelineShaderStageCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, load(shader), "main"};
    pci.layout = pl; VkPipeline pipe; CHECK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &pci, NULL, &pipe));
    VkDescriptorPoolSize ps[2] = {{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 1}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2}};
    VkDescriptorPoolCreateInfo dpci = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, 1, 2, ps};
    VkDescriptorPool dp; CHECK(vkCreateDescriptorPool(dev, &dpci, NULL, &dp));
    VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, dp, 1, &dsl};
    VkDescriptorSet ds; CHECK(vkAllocateDescriptorSets(dev, &dai, &ds));
    VkWriteDescriptorSetAccelerationStructureKHR wa = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR, NULL, 1, &tlas.as};
    VkDescriptorBufferInfo bo = {ob.buf, 0, VK_WHOLE_SIZE}, br = {rb.buf, 0, VK_WHOLE_SIZE};
    VkWriteDescriptorSet w[3] = {
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, &wa, ds, 0, 0, 1, VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds, 1, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &bo},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds, 2, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &br}};
    vkUpdateDescriptorSets(dev, 3, w, 0, NULL);

    VkQueue q; vkGetDeviceQueue(dev, 0, 0, &q);
    VkCommandPoolCreateInfo cpi = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, 0, 0};
    VkCommandPool cp; CHECK(vkCreateCommandPool(dev, &cpi, NULL, &cp));
    VkCommandBufferAllocateInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, NULL, cp, VK_COMMAND_BUFFER_LEVEL_PRIMARY, 1};
    VkCommandBuffer cb; CHECK(vkAllocateCommandBuffers(dev, &cbi, &cb));
    VkCommandBufferBeginInfo bgi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(vkBeginCommandBuffer(cb, &bgi));
    const VkAccelerationStructureBuildRangeInfoKHR* pr = ranges;
    pBuild(cb, 1, &bi, &pr);
    VkMemoryBarrier mb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, 0, 1, &mb, 0, NULL, 0, NULL);
    const VkAccelerationStructureBuildRangeInfoKHR* ptr = &trange;
    pBuild(cb, 1, &ti, &ptr);
    VkMemoryBarrier mb2 = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_SHADER_READ_BIT};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &mb2, 0, NULL, 0, NULL);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &ds, 0, NULL);
    vkCmdDispatch(cb, NR, 1, 1);
    CHECK(vkEndCommandBuffer(cb));
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 1, &cb};
    CHECK(vkQueueSubmit(q, 1, &si, VK_NULL_HANDLE)); CHECK(vkQueueWaitIdle(q));

    // expected: type (1 = triangle), t, instance, custom, primitive, geometry
    struct { uint32_t type; float t; uint32_t inst, cust, prim, geom; } want[NR] = {
        {1, 1.0f, 0, 5, 0, 0}, {1, 1.0f, 1, 9, 0, 0}, {0, -1.0f, 0, 0, 0, 0}, {1, 1.0f, 0, 5, 0, 0}, {1, 1.0f, 0, 5, 1, 0}};
    int bad = 0;
    const uint32_t* o = ob.map;
    for (int i = 0; i < NR; i++) {
        uint32_t type = o[i * 4]; float t; memcpy(&t, &o[i * 4 + 1], 4);
        uint32_t inst = o[i * 4 + 2] & 0xffff, cust = o[i * 4 + 2] >> 16, prim = o[i * 4 + 3] & 0xffff, geom = o[i * 4 + 3] >> 16;
        int ok = type == want[i].type && (type == 0 || (t > want[i].t - 1e-3f && t < want[i].t + 1e-3f && inst == want[i].inst && cust == want[i].cust && prim == want[i].prim && geom == want[i].geom));
        printf("[%s] ray %d: type %u t %.3f inst %u custom %u prim %u geom %u  %s\n", label, i, type, t, inst, cust, prim, geom, ok ? "ok" : "MISMATCH");
        bad += !ok;
    }
    return bad;
}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: rt_test <dir>\n"); return 2; }
    dir = argv[1];
    VkApplicationInfo app = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "rt_test", 1, "none", 1, VK_API_VERSION_1_3};
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &app, 0, NULL, 0, NULL};
    VkInstance inst; CHECK(vkCreateInstance(&ici, NULL, &inst));
    uint32_t n = 1; VkResult er = vkEnumeratePhysicalDevices(inst, &n, &phys); if (er != VK_SUCCESS && er != VK_INCOMPLETE) { fprintf(stderr, "enumerate: %d\n", er); return 2; }
    VkPhysicalDeviceProperties pp; vkGetPhysicalDeviceProperties(phys, &pp);
    uint32_t en = 0; vkEnumerateDeviceExtensionProperties(phys, NULL, &en, NULL);
    VkExtensionProperties* ex = malloc(en * sizeof *ex); vkEnumerateDeviceExtensionProperties(phys, NULL, &en, ex);
    int hasAS = 0, hasRQ = 0;
    for (uint32_t i = 0; i < en; i++) { hasAS |= !strcmp(ex[i].extensionName, "VK_KHR_acceleration_structure"); hasRQ |= !strcmp(ex[i].extensionName, "VK_KHR_ray_query"); }
    printf("device %s: acceleration_structure %d ray_query %d\n", pp.deviceName, hasAS, hasRQ);
    if (!hasAS || !hasRQ) { printf("SKIP: extensions missing\n"); return 77; }
    VkPhysicalDeviceBufferDeviceAddressFeatures bda = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES, NULL, VK_TRUE};
    VkPhysicalDeviceRayQueryFeaturesKHR rq = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR, &bda, VK_TRUE};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR af = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR, &rq, VK_TRUE};
    float prio = 1;
    VkDeviceQueueCreateInfo qi = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, NULL, 0, 0, 1, &prio};
    const char* dext[] = {"VK_KHR_acceleration_structure", "VK_KHR_ray_query", "VK_KHR_deferred_host_operations", "VK_KHR_buffer_device_address"};
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, &af, 0, 1, &qi, 0, NULL, 4, dext};
    CHECK(vkCreateDevice(phys, &dci, NULL, &dev));
    pCreateAS = (void*)vkGetDeviceProcAddr(dev, "vkCreateAccelerationStructureKHR");
    pSizes = (void*)vkGetDeviceProcAddr(dev, "vkGetAccelerationStructureBuildSizesKHR");
    pAddr = (void*)vkGetDeviceProcAddr(dev, "vkGetAccelerationStructureDeviceAddressKHR");
    pBuild = (void*)vkGetDeviceProcAddr(dev, "vkCmdBuildAccelerationStructuresKHR");
    pBda = (void*)vkGetDeviceProcAddr(dev, "vkGetBufferDeviceAddress");
    int bad = run("rt.spv", "opaque", 0);
    bad += run("rt.noopaque.spv", "noopaque", 0);
    printf(bad ? "FAILED (%d mismatches)\n" : "PASSED\n", bad);
    return bad ? 1 : 0;
}
